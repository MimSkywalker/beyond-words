from django.urls import reverse

from core.models import ContentModel


class Article(ContentModel):
    def get_absolute_url(self):
        return reverse("testapp:detail", args=[self.slug])
