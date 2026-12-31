import socket
import threading
import time
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model

from school import audio_probe
from school.audio_probe import AudioError, is_public, read_audio
from school.silent_mp3 import FRAME, silent_mp3
from tests.utils import fa

PUBLIC, PRIVATE = "93.184.216.34", "10.0.0.5"
MINUTE = silent_mp3(60)
URL = "https://audio.example.com/1.mp3"


def with_tag(sound, size):
    """Put an ID3 tag of this size before the sound, such as one with a picture."""
    sizes = bytes((size >> shift) & 0x7F for shift in [21, 14, 7, 0])
    return b"ID3\x04\0\0" + sizes + b"\xff" * size + sound


def with_frame_count(frames):
    """A variable bitrate file: its first frame says how many frames there are."""
    first = FRAME[:21] + b"Xing" + (1).to_bytes(4) + frames.to_bytes(4)
    return first.ljust(len(FRAME), b"\0") + FRAME * 20


class FakeSocket(socket.socket):
    """The server of the test has no certificate, so the secure part does nothing."""

    def do_handshake(self):
        pass


@pytest.fixture
def network(monkeypatch):
    """A small internet: names, their IP addresses, and one server that answers for all of them."""
    net = SimpleNamespace(
        names={"audio.example.com": [PUBLIC], "cdn.example.com": [PUBLIC]},
        pages={},
        connections=[],
        requests=[],
    )

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            host = self.headers["Host"]
            net.requests.append((host, self.path, self.headers["Range"]))
            net.pages[f"{host}{self.path}"](self)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    server.block_on_close = False
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()

    def look_up(host, port, **kwargs):
        if host not in net.names:
            raise socket.gaierror
        return [(None, None, None, "", (address, port)) for address in net.names[host]]

    def open_connection(address, timeout):
        net.connections.append(address)
        sock = FakeSocket()
        sock.settimeout(timeout)
        sock.connect(server.server_address)
        return sock

    monkeypatch.setattr(audio_probe.socket, "getaddrinfo", look_up)
    monkeypatch.setattr(audio_probe.socket, "create_connection", open_connection)
    context = SimpleNamespace(wrap_socket=lambda sock, **options: sock)
    monkeypatch.setattr(audio_probe.ssl, "create_default_context", lambda: context)
    yield net
    server.shutdown()
    server.server_close()


def file(content, ranges=True, kind="audio/mpeg"):
    def answer(handler):
        first, last = map(int, handler.headers["Range"].removeprefix("bytes=").split("-"))
        part = content[first : last + 1] if ranges else content
        handler.send_response(206 if ranges else 200)
        if ranges:
            end = first + len(part) - 1
            handler.send_header("Content-Range", f"bytes {first}-{end}/{len(content)}")
        handler.send_header("Content-Type", kind)
        handler.send_header("Content-Length", str(len(part)))
        handler.end_headers()
        try:
            handler.wfile.write(part)
        except OSError:
            pass  # The probe does not read all of it.

    return answer


def redirect(url):
    def answer(handler):
        handler.send_response(302)
        handler.send_header("Location", url)
        handler.end_headers()

    return answer


def status(code):
    def answer(handler):
        handler.send_response(code)
        handler.end_headers()

    return answer


def problem(url=URL):
    with pytest.raises(AudioError) as error:
        read_audio(url)
    return error.value.args[0]


@pytest.mark.parametrize("ranges", [True, False], ids=["parts", "whole file"])
def test_size_and_duration_of_a_plain_file(network, ranges):
    network.pages["audio.example.com/1.mp3"] = file(MINUTE, ranges)
    audio = read_audio(URL)
    assert (audio.size, audio.duration) == (len(MINUTE), timedelta(minutes=1))
    assert audio.is_estimate
    assert network.connections == [(PUBLIC, 443)]


def test_frame_count_of_the_file_wins_over_its_size(network):
    network.pages["audio.example.com/1.mp3"] = file(with_frame_count(60_417))
    audio = read_audio(URL)
    assert audio.duration == timedelta(minutes=24, seconds=10)
    assert audio.size < 5000


def test_large_picture_before_the_sound_is_jumped_over(network):
    content = with_tag(MINUTE, 3_000_000)
    network.pages["audio.example.com/1.mp3"] = file(content)
    audio = read_audio(URL)
    assert (audio.size, audio.duration) == (len(content), timedelta(minutes=1))
    assert network.requests[1][2].startswith("bytes=3000010-")
    # A site that always sends the whole file would send too much.
    network.pages["audio.example.com/1.mp3"] = file(content, ranges=False)
    assert problem() == audio_probe.FAR_SOUND
    small = with_tag(MINUTE, 200_000)
    network.pages["audio.example.com/1.mp3"] = file(small, ranges=False)
    assert read_audio(URL).duration == timedelta(minutes=1)


def test_redirects_are_followed_and_the_file_is_read_from_the_last_address(network):
    network.pages["audio.example.com/1.mp3"] = redirect("https://cdn.example.com/a/")
    path = "/%D9%82%D8%B3%D9%85%D8%AA%201.mp3"
    network.pages[f"cdn.example.com{path}"] = file(with_tag(MINUTE, 300_000))
    network.pages["cdn.example.com/a/"] = redirect(path)
    assert read_audio(URL).duration == timedelta(minutes=1)
    assert [request[1] for request in network.requests] == ["/1.mp3", "/a/", path, path]


def test_too_many_redirects(network):
    network.pages["audio.example.com/1.mp3"] = redirect(URL)
    assert problem() == audio_probe.TOO_MANY_REDIRECTS
    assert len(network.requests) == audio_probe.MAX_REDIRECTS + 1


@pytest.mark.parametrize("addresses", [[PRIVATE], [PUBLIC, PRIVATE], ["127.0.0.1"], ["::1"]])
def test_site_with_an_internal_address_is_never_opened(network, addresses):
    network.names["audio.example.com"] = addresses
    assert problem() == audio_probe.NOT_PUBLIC
    assert network.connections == []


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        ("http://inside.example.com/1.mp3", audio_probe.NOT_PUBLIC),
        ("file:///etc/passwd", audio_probe.BAD_LINK),
        ("https://cdn.example.com:5433/", audio_probe.BAD_LINK),
        ("https://user:secret@cdn.example.com/", audio_probe.BAD_LINK),
    ],
)
def test_every_redirect_is_checked_like_the_link_itself(network, target, expected):
    network.names["inside.example.com"] = [PRIVATE]
    network.pages["audio.example.com/1.mp3"] = redirect(target)
    assert problem() == expected
    assert len(network.connections) == 1
    assert problem(target) == expected
    assert len(network.connections) == 1


def test_name_is_looked_up_once_and_only_that_address_is_opened(network, monkeypatch):
    """A name that leads to a public address first and to an internal one after the check."""
    answers = [[PUBLIC], [PRIVATE]]
    monkeypatch.setattr(
        audio_probe.socket,
        "getaddrinfo",
        lambda host, port, **kwargs: [
            (None, None, None, "", (address, port)) for address in answers.pop(0)
        ],
    )
    network.pages["audio.example.com/1.mp3"] = file(MINUTE)
    read_audio(URL)
    assert network.connections == [(PUBLIC, 443)]
    assert answers == [[PRIVATE]]


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        (PUBLIC, True),
        ("2606:2800:220:1::1", True),
        ("192.168.1.1", False),
        ("169.254.169.254", False),
        ("100.64.0.1", False),
        ("0.0.0.0", False),  # noqa: S104
        ("224.0.0.1", False),
        ("fe80::1%eth0", False),
        ("fd00::1", False),
        ("::ffff:127.0.0.1", False),
        ("::ffff:93.184.216.34", True),
        ("64:ff9b::a00:5", False),
    ],
)
def test_public_addresses(address, expected):
    assert is_public(address) is expected


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (status(404), audio_probe.NOT_FOUND),
        (status(403), audio_probe.NO_ANSWER),
        (status(200), audio_probe.NO_SIZE),
        (file(b"<html>" * 50, kind="text/html; charset=utf-8"), audio_probe.NOT_MP3),
        (file(b"\0" * 5000), audio_probe.NOT_MP3),
        (file(b"", ranges=False), audio_probe.NOT_MP3),
        (file(with_tag(b"", 200_000)[:150_000]), audio_probe.NOT_MP3),
    ],
)
def test_wrong_answers_have_a_clear_message(network, reply, expected):
    network.pages["audio.example.com/1.mp3"] = reply
    assert problem() == expected


@pytest.mark.parametrize("url", ["", "audio.mp3", "ftp://audio.example.com/1", "https://[x/1.mp3"])
def test_wrong_links_open_nothing(network, url):
    assert problem(url) == audio_probe.BAD_LINK
    assert network.connections == []


def test_unknown_site(network):
    assert problem("https://unknown.example.com/1.mp3") == audio_probe.NO_ANSWER


def test_silent_site_has_a_limit_for_each_step(network, monkeypatch):
    monkeypatch.setattr(audio_probe, "STEP_SECONDS", 0.2)
    network.pages["audio.example.com/1.mp3"] = lambda handler: time.sleep(1)
    assert problem() == audio_probe.TOO_SLOW


def test_site_that_sends_one_byte_at_a_time_is_stopped(network, monkeypatch):
    monkeypatch.setattr(audio_probe, "TOTAL_SECONDS", 0.5)
    is_closed = threading.Event()

    def drip(handler):
        handler.send_response(200)
        handler.send_header("Content-Length", "1000000")
        handler.end_headers()
        try:
            while True:
                handler.wfile.write(b"x")
                time.sleep(0.02)
        except OSError:
            is_closed.set()

    network.pages["audio.example.com/1.mp3"] = drip
    start = time.monotonic()
    assert problem() == audio_probe.TOO_SLOW
    assert time.monotonic() - start < 3
    # The thread does not stay behind with an open connection.
    assert is_closed.wait(3)


def test_connection_that_opens_after_the_limit_is_closed_and_asks_nothing(network, monkeypatch):
    monkeypatch.setattr(audio_probe, "TOTAL_SECONDS", 0.1)
    is_over = threading.Event()
    opened = []
    open_connection = audio_probe.socket.create_connection

    def open_late(address, timeout):
        assert is_over.wait(3)
        opened.append(open_connection(address, timeout))
        return opened[0]

    monkeypatch.setattr(audio_probe.socket, "create_connection", open_late)
    network.pages["audio.example.com/1.mp3"] = file(MINUTE)
    before = set(threading.enumerate())
    assert problem() == audio_probe.TOO_SLOW
    [thread] = [item for item in set(threading.enumerate()) - before if item.name.endswith("(run)")]
    is_over.set()
    thread.join(3)
    assert not thread.is_alive()
    assert opened[0].fileno() == -1
    assert network.requests == []


@pytest.fixture
def fateme(client, db):
    user = get_user_model().objects.create_superuser("fateme", password="test")  # noqa: S106
    client.force_login(user)
    return client


VIEW = "/admin/school/episode/read-audio/"


def test_button_fills_in_the_values(fateme, network):
    page = fateme.get("/admin/school/episode/add/").content.decode()
    assert f'data-read-audio="{VIEW}"' in page
    network.pages["audio.example.com/1.mp3"] = file(MINUTE)
    answer = fateme.post(VIEW, {"url": URL}).json()
    assert (answer["file_size"], answer["duration"]) == (len(MINUTE), "0:01:00")
    assert "تخمین" in answer["message"]
    network.pages["audio.example.com/1.mp3"] = file(with_frame_count(2500))
    answer = fateme.post(VIEW, {"url": URL}).json()
    assert answer["message"] == fa("The size and the duration are filled in.")


def test_problem_is_told_in_persian_and_fills_in_nothing(fateme, network):
    network.names["audio.example.com"] = [PRIVATE]
    answer = fateme.post(VIEW, {"url": URL}).json()
    assert set(answer) == {"message"}
    assert answer["message"].startswith(fa("This link does not lead to a public site."))


def test_only_the_admin_can_use_the_button(client, db, network):
    assert "/admin/login/" in client.post(VIEW, {"url": URL}).url
    user = get_user_model().objects.create_user("staff", password="x", is_staff=True)  # noqa: S106
    client.force_login(user)
    assert client.post(VIEW, {"url": URL}).status_code == 403
    assert network.requests == []


def test_button_works_only_by_post(fateme):
    assert fateme.get(VIEW).status_code == 405
