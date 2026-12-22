from django.urls import path

from core.views import SectionPlaceholderView

app_name = "contact"

urlpatterns = [
    path("", SectionPlaceholderView.as_view(section_key="contact"), name="index"),
]
