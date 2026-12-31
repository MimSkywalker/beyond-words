"""The uploaded files in development. On the live site the web server or the storage sends them."""

import re

from django.http import HttpResponse
from django.views.static import serve

# "From this byte", or "from this byte to that one".
RANGE = re.compile(r"bytes=(\d+)-(\d*)")


def serve_media(request, path, document_root):
    """Like `serve` of Django, but it can also send a part of a file.

    Without that, a browser cannot jump forward or back in an audio file.
    """
    response = serve(request, path, document_root=document_root)
    if response.status_code != 200 or not response.streaming:
        return response
    response["Accept-Ranges"] = "bytes"
    match = RANGE.fullmatch(request.headers.get("Range", ""))
    if not match:
        return response
    content = b"".join(response.streaming_content)
    response.file_to_stream.close()
    first = int(match[1])
    last = min(int(match[2] or len(content)), len(content) - 1)
    if first > last:
        return HttpResponse(status=416, headers={"Content-Range": f"bytes */{len(content)}"})
    headers = {
        "Content-Type": response["Content-Type"],
        "Content-Range": f"bytes {first}-{last}/{len(content)}",
        "Accept-Ranges": "bytes",
    }
    return HttpResponse(content[first : last + 1], status=206, headers=headers)
