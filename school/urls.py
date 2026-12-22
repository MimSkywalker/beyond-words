from django.urls import path

from core.views import SectionPlaceholderView

app_name = "school"

urlpatterns = [
    path("", SectionPlaceholderView.as_view(section_key="school"), name="index"),
]
