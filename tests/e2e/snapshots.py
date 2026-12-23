"""Compare a screenshot with an approved reference image."""

import os
from io import BytesIO

from django.conf import settings
from PIL import Image, ImageChops

REFERENCES = settings.BASE_DIR / "tests/e2e/snapshots"
RESULTS = settings.BASE_DIR / "test-results/snapshots"

# A pixel is different if one of its colors is off by more than this (of 255).
COLOR_TOLERANCE = 32
# The largest part of the image that can be different.
AREA_TOLERANCE = 0.001


def compare(expected, actual):
    """Return the part of the image that is different, from 0 to 1, and a mask that shows it."""
    if expected.size != actual.size:
        return 1, None
    red, green, blue = ImageChops.difference(expected, actual).split()
    largest = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    mask = largest.point(lambda value: 255 if value > COLOR_TOLERANCE else 0)
    return mask.histogram()[255] / (mask.width * mask.height), mask


def check_snapshot(target, name):
    """Compare a page or a locator with its reference image.

    With UPDATE_SNAPSHOTS=1 the screenshot becomes the new reference image instead.
    """
    screenshot = target.screenshot(animations="disabled")
    actual = Image.open(BytesIO(screenshot)).convert("RGB")
    reference = REFERENCES / f"{name}.png"
    if os.environ.get("UPDATE_SNAPSHOTS"):
        REFERENCES.mkdir(exist_ok=True)
        actual.save(reference, optimize=True)
        return
    assert reference.exists(), f"There is no reference image {reference.name}."
    expected = Image.open(reference).convert("RGB")
    difference, mask = compare(expected, actual)
    if difference <= AREA_TOLERANCE:
        return
    RESULTS.mkdir(parents=True, exist_ok=True)
    actual.save(RESULTS / f"{name}-actual.png")
    if mask:
        mask.save(RESULTS / f"{name}-difference.png")
    raise AssertionError(
        f"{name} is different from its reference image: {difference:.2%} of the pixels, "
        f"size {actual.size} instead of {expected.size}. See {RESULTS}."
    )
