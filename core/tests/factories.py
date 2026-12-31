import factory
from django.utils import timezone

from core.models import Newsletter, Subscriber


class SubscriberFactory(factory.django.DjangoModelFactory):
    """A confirmed subscriber of the Persian newsletter."""

    class Meta:
        model = Subscriber

    email = factory.Sequence(lambda number: f"person{number}@example.com")
    language = "fa"
    status = Subscriber.Status.CONFIRMED
    confirmed_at = factory.LazyFunction(timezone.now)


class NewsletterFactory(factory.django.DjangoModelFactory):
    """A draft in Persian."""

    class Meta:
        model = Newsletter

    subject = "خبرنامهٔ نمونه"
    body_md = "متن نمونه"
    language = "fa"
