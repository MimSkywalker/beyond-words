"""The feed that Castbox and the other podcast apps read. It is only in Persian."""

import re

from django.contrib.syndication.views import Feed
from django.http import Http404
from django.urls import reverse
from django.utils.feedgenerator import Enclosure, Rss201rev2Feed
from django.utils.html import escape
from django.utils.text import Truncator

from core.faq import plain_text
from core.models import SiteSettings
from core.sections import get_section
from core.validators import PODCAST_IMAGE_MIN

from .models import Episode

ITUNES = "http://www.itunes.com/dtds/podcast-1.0.dtd"
MAX_DESCRIPTION = 4000
# Characters that XML does not allow. A text copied from another program can have them.
FORBIDDEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def clean(text):
    return FORBIDDEN.sub("", text)


class PodcastFeedGenerator(Rss201rev2Feed):
    """RSS with the tags of Apple Podcasts, which the other apps use too."""

    def rss_attributes(self):
        return super().rss_attributes() | {"xmlns:itunes": ITUNES}

    def add_root_elements(self, handler):
        super().add_root_elements(handler)
        name, category = self.feed["owner_name"], self.feed["category"]
        handler.addQuickElement("itunes:author", name)
        handler.addQuickElement("itunes:type", "episodic")
        handler.addQuickElement("itunes:explicit", "false")
        if self.feed["image_url"]:
            handler.addQuickElement("itunes:image", attrs={"href": self.feed["image_url"]})
        if self.feed["owner_email"]:
            handler.startElement("itunes:owner", {})
            handler.addQuickElement("itunes:name", name)
            handler.addQuickElement("itunes:email", self.feed["owner_email"])
            handler.endElement("itunes:owner")
        main, _slash, sub = category.partition("/")
        handler.startElement("itunes:category", {"text": main})
        if sub:
            handler.addQuickElement("itunes:category", attrs={"text": sub})
        handler.endElement("itunes:category")

    def add_item_elements(self, handler, item):
        super().add_item_elements(handler, item)
        handler.addQuickElement("itunes:episode", str(item["number"]))
        handler.addQuickElement("itunes:duration", str(item["seconds"]))
        handler.addQuickElement("itunes:explicit", "false")
        if item["image_url"]:
            handler.addQuickElement("itunes:image", attrs={"href": item["image_url"]})


class PodcastFeed(Feed):
    """The address has no language, so the texts and the links are in Persian.

    After the podcast is registered in the apps, the address of the feed must not change.
    """

    feed_type = PodcastFeedGenerator
    language = "fa"

    def get_object(self, request):
        site_settings = SiteSettings.load()
        if not get_section("school").is_enabled(site_settings):
            raise Http404("This section is turned off.")
        # The object of the feed: one feed serves many requests, so nothing is kept on `self`.
        return request, site_settings

    def title(self, obj):
        return clean(obj[1].podcast_title)

    def description(self, obj):
        return clean(obj[1].podcast_description) or self.title(obj)

    def link(self):
        return reverse("school:podcast")

    def feed_extra_kwargs(self, obj):
        request, site_settings = obj
        cover = site_settings.podcast_cover
        return {
            "image_url": request.build_absolute_uri(cover.url) if cover else "",
            "owner_name": clean(site_settings.display_name),
            "owner_email": site_settings.podcast_owner_email,
            "category": site_settings.podcast_category,
        }

    def items(self, obj):
        request, _settings = obj
        episodes = list(Episode.objects.published())
        for episode in episodes:
            # Apps refuse a small image, and show the cover of the podcast when there is none.
            has_image = episode.cover and (episode.cover_side or 0) >= PODCAST_IMAGE_MIN
            episode.image_url = request.build_absolute_uri(episode.cover.url) if has_image else ""
        return episodes

    def item_title(self, episode):
        return clean(episode.title)

    def item_description(self, episode):
        text = episode.summary.strip() or plain_text(episode.body_html)
        # Apps read this as HTML.
        return escape(Truncator(clean(text)).chars(MAX_DESCRIPTION))

    def item_guid(self, episode):
        return str(episode.guid)

    # An address could change, and an app would then show every episode as a new one.
    item_guid_is_permalink = False

    def item_pubdate(self, episode):
        return episode.published_at

    def item_enclosures(self, episode):
        return [Enclosure(episode.audio_url, str(episode.file_size), "audio/mpeg")]

    def item_extra_kwargs(self, episode):
        return {
            "number": episode.number,
            "seconds": round(episode.duration.total_seconds()),
            "image_url": episode.image_url,
        }
