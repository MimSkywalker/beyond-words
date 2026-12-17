import os

# Playwright keeps an event loop running in the test thread, and Django then
# refuses normal database calls. The tests are not async, so this is safe here.
os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
