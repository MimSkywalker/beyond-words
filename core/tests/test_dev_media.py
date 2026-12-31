import pytest
from django.http import Http404

from core.dev_media import serve_media


@pytest.fixture
def ask(rf, tmp_path):
    (tmp_path / "sound.mp3").write_bytes(b"0123456789")

    def run(name="sound.mp3", **headers):
        response = serve_media(rf.get("/", headers=headers), name, document_root=tmp_path)
        content = b"".join(response.streaming_content) if response.streaming else response.content
        return response.status_code, content, response.headers.get("Content-Range")

    return run


@pytest.mark.parametrize(
    ("asked", "expected"),
    [
        ("bytes=0-", (206, b"0123456789", "bytes 0-9/10")),
        ("bytes=4-6", (206, b"456", "bytes 4-6/10")),
        ("bytes=8-99", (206, b"89", "bytes 8-9/10")),
        ("bytes=10-", (416, b"", "bytes */10")),
        # Other forms are allowed to get the whole file.
        ("bytes=-3", (200, b"0123456789", None)),
        ("bytes=0-1,4-5", (200, b"0123456789", None)),
    ],
)
def test_part_of_a_file(ask, asked, expected):
    assert ask(range=asked) == expected


def test_whole_file_and_a_missing_one(ask):
    assert ask() == (200, b"0123456789", None)
    with pytest.raises(Http404):
        ask("other.mp3", range="bytes=0-")
