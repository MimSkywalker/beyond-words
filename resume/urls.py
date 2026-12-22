from django.urls import path

from core.views import SectionPlaceholderView

app_name = "resume"

urlpatterns = [
    path("", SectionPlaceholderView.as_view(section_key="resume"), name="index"),
]
