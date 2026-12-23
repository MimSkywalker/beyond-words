from django.urls import path

from core.views import SectionPlaceholderView

app_name = "journal"

urlpatterns = [
    path("", SectionPlaceholderView.as_view(section_key="journal"), name="index"),
]
