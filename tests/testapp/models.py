from django.urls import reverse

from core.models import ContentModel
from core.wikilinks import register_wikilinks


@register_wikilinks("journal")
class Article(ContentModel):
    def get_absolute_url(self):
        return reverse("testapp:detail", args=[self.slug])
