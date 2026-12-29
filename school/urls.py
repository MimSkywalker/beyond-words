from django.urls import path

from .views import EpisodeDetailView, LessonDetailView, LessonListView, PodcastView

app_name = "school"

urlpatterns = [
    path("", LessonListView.as_view(), name="index"),
    path("topic/<slug:slug>/", LessonListView.as_view(), name="topic"),
    path("lessons/<slug:slug>/", LessonDetailView.as_view(), name="lesson"),
    path("podcast/", PodcastView.as_view(), name="podcast"),
    path("podcast/<slug:slug>/", EpisodeDetailView.as_view(), name="episode"),
]
