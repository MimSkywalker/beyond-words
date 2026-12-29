from django.db.models import Case, Q, When
from django.shortcuts import get_object_or_404
from django.utils.functional import cached_property
from django.utils.translation import get_language
from django.views.generic import DetailView, ListView

from core.faq import faq_json_ld
from core.models import SiteSettings, Topic
from core.sharing import share_links
from core.views import ContentDetailMixin, ContentListMixin, PartialListMixin

from .models import Episode, Lesson
from .platforms import platform_links

RELATED_COUNT = 3
LATEST_EPISODES = 3


def visible_lessons():
    return Lesson.objects.published().visible_in(get_language())


def visible_episodes():
    return Episode.objects.published().visible_in(get_language())


def item_context(request, item):
    """Return what the page of a lesson and the page of an episode both show."""
    questions = list(item.questions.visible_in(get_language()))
    answers = " ".join(question.answer_html for question in questions)
    url = request.build_absolute_uri(item.get_absolute_url())
    return {
        "questions": questions,
        "faq_json_ld": faq_json_ld(questions) if questions else "",
        # A formula or a diagram can also be only in an answer.
        "has_math": item.has_math or 'class="math-' in answers,
        "has_mermaid": item.has_mermaid or 'class="mermaid"' in answers,
        "share_url": url,
        "share_links": share_links(url, item.title),
    }


def neighbors(item, others):
    """Return the item before this one and the one after it, by date."""
    older = Q(published_at__lt=item.published_at) | Q(
        published_at=item.published_at, created_at__lt=item.created_at
    )
    return others.filter(older).first(), others.exclude(older).last()


class LessonListView(PartialListMixin, ContentListMixin, ListView):
    """The first page of the school: all lessons, or the ones of the topic in the address."""

    section_key = "school"
    model = Lesson
    template_name = "school/lesson_list.html"
    partial_template_name = "school/lesson_results.html"
    context_object_name = "lessons"
    paginate_by = 9

    @cached_property
    def topic(self):
        slug = self.kwargs.get("slug")
        return get_object_or_404(Topic, slug=slug) if slug else None

    def get_queryset(self):
        lessons = super().get_queryset().select_related("topic")
        return lessons.filter(topic=self.topic) if self.topic else lessons

    def get_context_data(self, **kwargs):
        # A topic without a lesson in this language is not offered.
        topics = Topic.objects.filter(lessons__in=visible_lessons()).distinct()
        # The database is asked for the episodes only when the template shows them.
        episodes = visible_episodes()[:LATEST_EPISODES]
        return super().get_context_data(
            topic=self.topic, topics=topics, episodes=episodes, **kwargs
        )


class LessonDetailView(ContentDetailMixin, DetailView):
    section_key = "school"
    model = Lesson
    template_name = "school/lesson_detail.html"
    context_object_name = "lesson"

    def get_queryset(self):
        return super().get_queryset().select_related("topic", "author")

    def get_context_data(self, **kwargs):
        lesson = self.object
        others = visible_lessons().exclude(pk=lesson.pk).select_related("topic")
        previous_lesson, next_lesson = neighbors(lesson, others)
        return super().get_context_data(
            **item_context(self.request, lesson),
            attachments=lesson.attachments.visible_in(get_language()),
            previous_lesson=previous_lesson,
            next_lesson=next_lesson,
            related_lessons=others.filter(topic=lesson.topic)[:RELATED_COUNT],
            **kwargs,
        )


class PodcastView(PartialListMixin, ContentListMixin, ListView):
    """The podcast: its newest episode on every page, and the older ones in a list."""

    section_key = "school"
    model = Episode
    template_name = "school/podcast.html"
    partial_template_name = "school/podcast_results.html"
    context_object_name = "episodes"
    paginate_by = 20

    def get_queryset(self):
        episodes = super().get_queryset()
        self.latest = episodes.first()
        return episodes.exclude(pk=self.latest.pk) if self.latest else episodes

    def get_context_data(self, **kwargs):
        links = platform_links(SiteSettings.load())
        return super().get_context_data(latest=self.latest, platform_links=links, **kwargs)


class EpisodeDetailView(ContentDetailMixin, DetailView):
    section_key = "school"
    model = Episode
    template_name = "school/episode_detail.html"
    context_object_name = "episode"

    def get_context_data(self, **kwargs):
        episode = self.object
        others = visible_episodes().exclude(pk=episode.pk)
        previous_episode, next_episode = neighbors(episode, others)
        return super().get_context_data(
            **item_context(self.request, episode),
            platform_links=platform_links(SiteSettings.load(), episode),
            previous_episode=previous_episode,
            next_episode=next_episode,
            related_episodes=related_episodes(episode, others),
            **kwargs,
        )


def related_episodes(episode, others):
    """Return the newest episodes: first those of the same topic, then the other ones."""
    if episode.topic_id:
        is_other_topic = Case(When(topic=episode.topic_id, then=0), default=1)
        others = others.order_by(is_other_topic, *Episode._meta.ordering)
    return others[:RELATED_COUNT]
