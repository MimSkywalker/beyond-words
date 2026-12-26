from playwright.sync_api import expect


def settle(page):
    """Wait for the last preview. "networkidle" never comes after a frame is replaced."""
    page.wait_for_timeout(600)
    expect(page.locator(".markdown-editor-loading")).to_have_count(0)


def get_side(locator):
    """Return the side of the box where the text starts."""
    return locator.evaluate(
        """(element) => {
            const range = document.createRange();
            range.selectNodeContents(element);
            const text = range.getClientRects()[0];
            const box = element.getBoundingClientRect();
            return text.left - box.left < box.right - text.right ? "left" : "right";
        }"""
    )
