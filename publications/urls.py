from django.urls import path

from core.views import SectionPlaceholderView

app_name = "publications"

urlpatterns = [
    path("", SectionPlaceholderView.as_view(section_key="publications"), name="index"),
]
