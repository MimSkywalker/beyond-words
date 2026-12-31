"""Demo subscribers and newsletters. Every address is invented and is at example.com, where no
email can reach a person.
"""

from datetime import UTC, datetime, timedelta

from core.models import Delivery, Newsletter, Subscriber

START = datetime(2026, 11, 20, 8, 30, tzinfo=UTC)
SENT_AT = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)

Status = Subscriber.Status
# Number, language and status: 20 people.
GROUPS = [
    (9, "fa", Status.CONFIRMED),
    (4, "en", Status.CONFIRMED),
    (3, "fa", Status.WAITING),
    (1, "en", Status.WAITING),
    (2, "fa", Status.UNSUBSCRIBED),
    (1, "en", Status.UNSUBSCRIBED),
]

DRAFT = {
    "language": "fa",
    "subject": "تازه‌های آذر",
    "summary": "یک مطلب دربارهٔ آواها، نگاهی به مطابقه و قسمت تازهٔ پادکست.",
    "body_md": (
        "سلام،\n\n"
        "در این ماه دو مطلب آموزشی و یک قسمت پادکست منتشر شد. امیدوارم برایتان سودمند باشد."
    ),
}
SENT = {
    "language": "en",
    "subject": "News of November",
    "summary": "A lesson on metaphor, and a new episode of the podcast.",
    "body_md": "Hello,\n\nThis month there is **one lesson** and one episode of the podcast.",
}
# The slugs of the lessons and of the episodes. The school has them.
ITEMS = [
    (
        DRAFT,
        ["how-speech-sounds-are-made", "agreement-across-languages"],
        ["metaphor-in-everyday-speech"],
    ),
    (SENT, ["metaphor-and-the-human-mind"], ["language-and-the-structure-of-mind"]),
]


def make_people():
    number = 0
    for count, language, status in GROUPS:
        for _ in range(count):
            number += 1
            signed_up = START + timedelta(days=number // 2, minutes=37 * number)
            person = Subscriber(
                email=f"demo-{number:02}@example.com",
                language=language,
                status=status,
                created_at=signed_up,
                requested_at=signed_up,
            )
            if status != Status.WAITING:
                person.confirmed_at = signed_up + timedelta(hours=1)
            if status == Status.UNSUBSCRIBED:
                person.unsubscribed_at = signed_up + timedelta(days=8)
            yield person


def seed():
    for person in make_people():
        if not Subscriber.objects.filter(email=person.email).exists():
            person.save()
    Newsletter.objects.get_or_create(**DRAFT)
    sent, is_new = Newsletter.objects.get_or_create(
        **SENT,
        defaults={
            "status": Newsletter.Status.SENT,
            "queued_at": SENT_AT,
            "finished_at": SENT_AT + timedelta(minutes=5),
        },
    )
    if is_new:
        readers = Subscriber.objects.filter(
            email__startswith="demo-", language="en", status=Status.CONFIRMED
        )
        Delivery.objects.bulk_create(
            Delivery(
                newsletter=sent,
                subscriber=person,
                status=Delivery.Status.SENT,
                tries=1,
                tried_at=SENT_AT,
            )
            for person in readers
        )


def add_items():
    """Choose the lessons and episodes, after the school has them."""
    from school.models import Episode, Lesson

    for values, lessons, episodes in ITEMS:
        for newsletter in Newsletter.objects.filter(**values, lessons=None, episodes=None):
            newsletter.lessons.set(Lesson.objects.filter(slug__in=lessons))
            newsletter.episodes.set(Episode.objects.filter(slug__in=episodes))


def reset():
    """Delete what the seed made. A newsletter that a person changed is kept."""
    for values in [DRAFT, SENT]:
        Newsletter.objects.filter(**values).delete()
    addresses = [person.email for person in make_people()]
    Subscriber.objects.filter(email__in=addresses).delete()
