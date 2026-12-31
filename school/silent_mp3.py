"""A silent MP3 file, for the demo episodes and the tests."""

FRAMES_PER_SECOND = 1000 / 24
# One frame of 24 milliseconds: MPEG-1 Layer III, 32 kbit/s, 48 kHz, mono, without any sound in it.
HEADER = bytes([0xFF, 0xFB, 0x14, 0xC4])
FRAME = HEADER.ljust(96, b"\0")


def silent_mp3(seconds):
    return FRAME * round(seconds * FRAMES_PER_SECOND)
