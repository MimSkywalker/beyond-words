from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("admin/", admin.site.urls),
    # Always Persian, whatever language the browser asks for.
    path("", RedirectView.as_view(url="/fa/"), name="root"),
]

# Uploaded files. Empty when DEBUG is off: there the web server serves them.
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

urlpatterns += i18n_patterns(
    path("", include("core.urls")),
    path("resume/", include("resume.urls")),
    path("publications/", include("publications.urls")),
    path("school/", include("school.urls")),
    path("journal/", include("journal.urls")),
    path("contact/", include("contact.urls")),
)
