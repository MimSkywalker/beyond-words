from django.conf.urls.i18n import i18n_patterns
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("admin/", admin.site.urls),
    # Always Persian, whatever language the browser asks for.
    path("", RedirectView.as_view(url="/fa/"), name="root"),
]

urlpatterns += i18n_patterns(
    path("", include("core.urls")),
)
