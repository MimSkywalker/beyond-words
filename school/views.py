from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils.functional import cached_property
from django.utils.translation import get_language
from django.views.generic import DetailView, ListView

from core.faq import faq_json_ld
from core.models import Topic
from core.sharing import share_links
from core.views import ContentDetailMixin, ContentListMixin, PartialListMixin

from .models import Lesson

RELATED_COUNT = 3


def visible_lessons():
    return Lesson.objects.published().visible_in(get_language())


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
        return super().get_context_data(topic=self.topic, topics=topics, **kwargs)


class LessonDetailView(ContentDetailMixin, DetailView):
    section_key = "school"
    model = Lesson
    template_name = "school/lesson_detail.html"
    context_object_name = "lesson"

    def get_queryset(self):
        return super().get_queryset().select_related("topic", "author")

    def get_context_data(self, **kwargs):
        lesson, language = self.object, get_language()
        questions = list(lesson.questions.visible_in(language))
        answers = " ".join(item.answer_html for item in questions)
        others = visible_lessons().exclude(pk=lesson.pk).select_related("topic")
        older = Q(published_at__lt=lesson.published_at) | Q(
            published_at=lesson.published_at, created_at__lt=lesson.created_at
        )
        url = self.request.build_absolute_uri(lesson.get_absolute_url())
        return super().get_context_data(
            questions=questions,
            faq_json_ld=faq_json_ld(questions) if questions else "",
            # A formula or a diagram can also be only in an answer.
            has_math=lesson.has_math or 'class="math-' in answers,
            has_mermaid=lesson.has_mermaid or 'class="mermaid"' in answers,
            attachments=lesson.attachments.visible_in(language),
            share_url=url,
            share_links=share_links(url, lesson.title),
            previous_lesson=others.filter(older).first(),
            next_lesson=others.exclude(older).last(),
            related_lessons=others.filter(topic=lesson.topic)[:RELATED_COUNT],
            **kwargs,
        )
