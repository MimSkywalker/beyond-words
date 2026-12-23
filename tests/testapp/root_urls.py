"""The real URLs of the site, plus the pages of the test app."""

from django.conf.urls.i18n import i18n_patterns
from django.urls import include, path

from config.urls import handler404  # noqa: F401
from config.urls import urlpatterns as site_urlpatterns

urlpatterns = [
    *site_urlpatterns,
    *i18n_patterns(path("articles/", include("tests.testapp.urls"))),
]
