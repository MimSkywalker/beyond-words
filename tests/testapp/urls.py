from django.urls import path
from django.views.generic import DetailView, ListView

from core.views import ContentDetailMixin, ContentListMixin

from .models import Article

app_name = "testapp"


class ArticleListView(ContentListMixin, ListView):
    section_key = "journal"
    model = Article


class ArticleDetailView(ContentDetailMixin, DetailView):
    section_key = "journal"
    model = Article
    template_name = "core/content_detail.html"


urlpatterns = [
    path("", ArticleListView.as_view(), name="list"),
    path("<slug:slug>/", ArticleDetailView.as_view(), name="detail"),
]
