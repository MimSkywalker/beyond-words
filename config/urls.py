from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path
from django.views.generic import RedirectView, TemplateView

from core.dev_media import serve_media
from core.editor import markdown_preview
from core.sitemaps import SITEMAPS
from school.feeds import PodcastFeed

handler404 = "core.views.page_not_found"

urlpatterns = [
    path("admin/markdown-preview/", markdown_preview, name="markdown_preview"),
    path("admin/", admin.site.urls),
    path("sitemap.xml", sitemap, {"sitemaps": SITEMAPS}, name="sitemap"),
    path(
        "robots.txt",
        TemplateView.as_view(template_name="robots.txt", content_type="text/plain"),
        name="robots",
    ),
    # Podcast apps remember this address, so it must never change.
    path("podcast/feed.xml", PodcastFeed(), name="podcast_feed"),
    # Always Persian, whatever language the browser asks for.
    path("", RedirectView.as_view(url="/fa/"), name="root"),
]

# Uploaded files. Empty when DEBUG is off: there the web server serves them.
urlpatterns += static(settings.MEDIA_URL, serve_media, document_root=settings.MEDIA_ROOT)

urlpatterns += i18n_patterns(
    path("", include("core.urls")),
    path("resume/", include("resume.urls")),
    path("publications/", include("publications.urls")),
    path("school/", include("school.urls")),
    path("journal/", include("journal.urls")),
    path("contact/", include("contact.urls")),
)

if settings.STYLEGUIDE:
    from core.styleguide import StyleguideView

    urlpatterns += i18n_patterns(
        path("dev/styleguide/", StyleguideView.as_view(), name="styleguide")
    )
