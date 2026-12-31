import factory
from django.utils import timezone

from core.models import Subscriber


class SubscriberFactory(factory.django.DjangoModelFactory):
    """A confirmed subscriber of the Persian newsletter."""

    class Meta:
        model = Subscriber

    email = factory.Sequence(lambda number: f"person{number}@example.com")
    language = "fa"
    status = Subscriber.Status.CONFIRMED
    confirmed_at = factory.LazyFunction(timezone.now)
