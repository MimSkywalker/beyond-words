"""Read the size and the duration of an MP3 file from its link, without downloading all of it.

The link comes from a form, and the server opens it. So a wrong link must not reach a service inside
the network of the server, and a slow or endless answer must not keep the server busy.
"""

import http.client
import ipaddress
import re
import socket
import ssl
import threading
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urljoin, urlsplit

from django.utils.encoding import iri_to_uri
from django.utils.translation import gettext_lazy as _
from mutagen import MutagenError
from mutagen.mp3 import MPEGInfo

PORTS = {"http": 80, "https": 443}
MAX_REDIRECTS = 5
# Opening a secure connection alone can take 7 seconds on a slow line.
STEP_SECONDS = 10
TOTAL_SECONDS = 20
MAX_BYTES = 1024 * 1024
# Enough for the first frames of the sound, which tell the duration.
PART_BYTES = 128 * 1024

REDIRECTS = {301, 302, 303, 307, 308}
CONTENT_RANGE = re.compile(r"bytes (\d+)-\d+/(\d+)")
USER_AGENT = "podcast-file-check/1.0"

# An IPv4 address, possibly a private one, can hide in an address of this network (NAT64).
NAT64 = ipaddress.ip_network("64:ff9b::/96")

ID3_HEADER_BYTES = 10
ID3_FOOTER_FLAG = 0x10


class AudioError(Exception):
    """The file could not be read. The message is for the person in the admin."""


BAD_LINK = _("This link cannot be used. It must start with https:// or http://.")
NOT_PUBLIC = _("This link does not lead to a public site.")
NO_ANSWER = _("The site of the file did not answer. Check the link, or try again later.")
TOO_SLOW = _("The site of the file is too slow. Try again later.")
TOO_MANY_REDIRECTS = _("This link leads from one address to another too many times.")
NOT_FOUND = _("There is no file at this link.")
NO_SIZE = _("The site of the file does not tell the size of the file.")
FAR_SOUND = _("The sound starts too far from the start of this file.")
NOT_MP3 = _("This is not an MP3 file. The link must open the file itself, and not a page.")


@dataclass(frozen=True)
class AudioDetails:
    size: int
    duration: timedelta
    # The file does not say its duration, so it comes from the size and the first frames.
    is_estimate: bool


def read_audio(url):
    """Return the `AudioDetails` of the file, or raise `AudioError`."""
    probe = Probe()
    # The time limit of a socket is only for one step, and finding the address of a site has none.
    # In a thread of its own, the whole work has one limit.
    thread = threading.Thread(target=probe.run, args=(url,), daemon=True)
    thread.start()
    thread.join(TOTAL_SECONDS)
    if thread.is_alive():
        probe.stop()
        raise AudioError(TOO_SLOW)
    if probe.error:
        raise probe.error
    return probe.result


class Probe:
    def __init__(self):
        self.result = None
        self.error = None
        self.socket = None
        self.is_stopped = False
        # So that `stop` closes the connection, or `use` sees that it is too late for a new one.
        self.lock = threading.Lock()
        self.bytes_left = MAX_BYTES
        self.redirects_left = MAX_REDIRECTS

    def run(self, url):
        try:
            self.result = self.read(url)
        except AudioError as error:
            self.error = error
        except TimeoutError:
            self.error = AudioError(TOO_SLOW)
        except (OSError, http.client.HTTPException):
            self.error = AudioError(NO_ANSWER)
        except Exception as error:  # Shown by `read_audio`, and not lost in the thread.
            self.error = error

    def stop(self):
        """End the work of the thread, also while it waits for the other site."""
        with self.lock:
            self.is_stopped = True
            if self.socket:
                try:
                    self.socket.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass  # It is already closed.

    def use(self, connected_socket):
        """Remember the open connection for `stop`, or close it if the time is already over."""
        with self.lock:
            if self.is_stopped:
                connected_socket.close()
                raise TimeoutError
            self.socket = connected_socket

    def read(self, url):
        url, size, data = self.fetch(iri_to_uri(url.strip()), 0)
        start = end_of_tag(data)
        if start:
            # The tag before the sound can hold a large picture. Jump over it.
            if start >= size:
                raise AudioError(NOT_MP3)
            _url, size, data = self.fetch(url, start)
        try:
            info = MPEGInfo(PartOfFile(data, start, size), offset=start)
        except (MutagenError, EOFError, ValueError) as error:
            raise AudioError(NOT_MP3) from error
        if info.layer != 3 or info.sketchy or info.length <= 0:
            raise AudioError(NOT_MP3)
        return AudioDetails(
            size=size,
            duration=timedelta(seconds=max(1, round(info.length))),
            # What mutagen does when the file does not tell its number of frames.
            is_estimate=info.length == 8 * (size - info.frame_offset) / info.bitrate,
        )

    def fetch(self, url, start):
        """Return the last address, the size of the file, and a part of it from `start`."""
        while True:
            connection = self.open(url, start)
            try:
                response = connection.getresponse()
                if response.status not in REDIRECTS:
                    return url, *self.read_part(response, start)
                location = response.getheader("Location")
            finally:
                connection.close()
            if not location:
                raise AudioError(NO_ANSWER)
            if not self.redirects_left:
                raise AudioError(TOO_MANY_REDIRECTS)
            self.redirects_left -= 1
            # Python reads a header as Latin-1, but a Persian file name in it is UTF-8.
            location = location.encode("latin-1").decode("utf-8", "replace")
            url = iri_to_uri(urljoin(url, location))

    def open(self, url, start):
        """Ask for a part of the file. Every address is checked here, also after a redirect."""
        try:
            parts = urlsplit(url)
            host, port = parts.hostname, parts.port or PORTS.get(parts.scheme)
        except ValueError as error:
            raise AudioError(BAD_LINK) from error
        if parts.scheme not in PORTS or not host or parts.username or parts.password:
            raise AudioError(BAD_LINK)
        if port not in PORTS.values():
            raise AudioError(BAD_LINK)
        connection = CheckedConnection(host, port, parts.scheme, self)
        path = f"{parts.path or '/'}{'?' + parts.query if parts.query else ''}"
        headers = {
            "Range": f"bytes={start}-{start + PART_BYTES - 1}",
            "User-Agent": USER_AGENT,
        }
        try:
            connection.request("GET", path, headers=headers)
        except BaseException:
            connection.close()
            raise
        return connection

    def read_part(self, response, start):
        """Return the size of the whole file, and its bytes from `start`."""
        if response.status in {404, 410}:
            raise AudioError(NOT_FOUND)
        if response.getheader("Content-Type", "").startswith("text/"):
            raise AudioError(NOT_MP3)
        if response.status == http.client.PARTIAL_CONTENT:
            match = CONTENT_RANGE.fullmatch(response.getheader("Content-Range", ""))
            if not match or int(match[1]) != start:
                raise AudioError(NO_SIZE)
            return int(match[2]), self.read_bytes(response, PART_BYTES)
        if response.status != http.client.OK:
            raise AudioError(NO_ANSWER)
        size = response.getheader("Content-Length", "")
        if not size.isdecimal():
            raise AudioError(NO_SIZE)
        # This site always sends the file from its start.
        return int(size), self.read_bytes(response, start + PART_BYTES)[start:]

    def read_bytes(self, response, count):
        if count > self.bytes_left:
            raise AudioError(FAR_SOUND)
        data = b""
        # Small steps, so that `stop` works between them.
        while len(data) < count and not self.is_stopped:
            step = response.read1(count - len(data))
            if not step:
                break
            data += step
        self.bytes_left -= len(data)
        return data


class CheckedConnection(http.client.HTTPConnection):
    """A connection that opens only a public address, and exactly the one that was checked.

    If the name was looked up again after the check, it could lead to another address.
    """

    def __init__(self, host, port, scheme, probe):
        # `port` is the default one of the scheme, so the header "Host" does not name it.
        self.default_port = PORTS[scheme]
        super().__init__(host, port, timeout=STEP_SECONDS)
        self.scheme = scheme
        self.probe = probe

    def connect(self):
        for address in public_addresses(self.host, self.port):
            if self.probe.is_stopped:
                raise TimeoutError
            try:
                self.sock = socket.create_connection((address, self.port), timeout=STEP_SECONDS)
                break
            except OSError as error:
                last_error = error
        else:
            raise last_error
        self.probe.use(self.sock)
        if self.scheme == "https":
            context = ssl.create_default_context()
            # The handshake comes after `use`, so that `stop` can end it too.
            self.sock = context.wrap_socket(
                self.sock, server_hostname=self.host, do_handshake_on_connect=False
            )
            self.probe.use(self.sock)
            self.sock.do_handshake()


def public_addresses(host, port):
    """Return the IP addresses of a site. One that is not public refuses the whole site."""
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as error:
        raise AudioError(NO_ANSWER) from error
    addresses = list(dict.fromkeys(item[4][0] for item in found))
    if not addresses or not all(is_public(address) for address in addresses):
        raise AudioError(NOT_PUBLIC)
    return addresses


def is_public(address):
    ip = ipaddress.ip_address(address.partition("%")[0])
    ip = getattr(ip, "ipv4_mapped", None) or ip
    if ip.version == 6 and ip in NAT64:
        return False
    return ip.is_global and not ip.is_multicast


def end_of_tag(data):
    """Return where the sound starts: after the ID3 tag, or at 0 without one."""
    if len(data) < ID3_HEADER_BYTES or data[:3] != b"ID3":
        return 0
    # Only seven bits of each of the four bytes count.
    size = sum((byte & 0x7F) << (21 - 7 * place) for place, byte in enumerate(data[6:10]))
    footer = ID3_HEADER_BYTES if data[5] & ID3_FOOTER_FLAG else 0
    return ID3_HEADER_BYTES + size + footer


class PartOfFile:
    """Looks to mutagen like the whole file, but has only the bytes from `start`.

    mutagen needs the size of the whole file for the duration.
    """

    def __init__(self, data, start, size):
        self.data, self.start, self.size = data, start, size
        self.position = 0

    def seek(self, offset, whence=0):
        self.position = offset + [0, self.position, self.size][whence]
        return self.position

    def tell(self):
        return self.position

    def read(self, count=-1):
        first = self.position - self.start
        if first < 0:
            return b""
        part = self.data[first:] if count < 0 else self.data[first : first + count]
        self.position += len(part)
        return part
