from playwright.sync_api import expect


def settle(page):
    """Wait for the last preview. "networkidle" never comes after a frame is replaced."""
    page.wait_for_timeout(600)
    expect(page.locator(".markdown-editor-loading")).to_have_count(0)
