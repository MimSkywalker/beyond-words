from django.urls import path

from .views import LessonDetailView, LessonListView

app_name = "school"

urlpatterns = [
    path("", LessonListView.as_view(), name="index"),
    path("topic/<slug:slug>/", LessonListView.as_view(), name="topic"),
    path("lessons/<slug:slug>/", LessonDetailView.as_view(), name="lesson"),
]
