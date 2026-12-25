"""Demo messages of the contact form. Every person here is invented, and the addresses and numbers
are fake, because this repository is public. The services are not demo data: a migration makes them.
"""

from datetime import UTC, datetime

from core.models import SiteSettings

from .models import ContactMessage, Service

PHONE = "+98 000 000 0000"

MESSAGES = [
    {
        "name": "سارا نمونه",
        "email": "sara@example.com",
        "phone": PHONE,
        "subject": "مشاوره در پایان‌نامه و پژوهش",
        "body": (
            "سلام\n"
            "موضوع پایان‌نامه‌ام مکث در گفتار روزمرهٔ فارسی است و هنوز روش گردآوری داده را "
            "انتخاب نکرده‌ام.\n"
            "آیا می‌توانیم دربارهٔ آن گفت‌وگو کنیم؟"
        ),
        "language": "fa",
        "created_at": datetime(2026, 12, 20, 7, 40, tzinfo=UTC),
        "is_read": False,
    },
    {
        "name": "Emma Sample",
        "email": "emma@example.com",
        "phone": "",
        "subject": "ویرایش و ترجمهٔ متن",
        "body": (
            "Hello,\n"
            "I have a short article on Persian syntax, written in English. "
            "Do you also edit English texts?\n"
            "Best wishes,\n"
            "Emma"
        ),
        "language": "en",
        "created_at": datetime(2026, 12, 17, 15, 5, tzinfo=UTC),
        "is_read": False,
    },
    {
        "name": "علی نمونه",
        "email": "ali@example.com",
        "phone": "",
        "subject": "تدریس مبانی زبان‌شناسی",
        "body": (
            "سلام، رشتهٔ من زبان‌شناسی نبوده است. "
            "برای آشنایی با آواشناسی و نحو، بهتر است از کدام شروع کنم؟"
        ),
        "language": "fa",
        "created_at": datetime(2026, 12, 12, 17, 30, tzinfo=UTC),
        "is_read": True,
    },
    {
        "name": "Daniel Sample",
        "email": "daniel@example.com",
        "phone": PHONE,
        "subject": "سخنرانی و برگزاری کارگاه",
        "body": (
            "Dear Fateme,\n"
            "Our student group is planning an online meeting about language and mind. "
            "Would you like to give a talk?"
        ),
        "language": "en",
        "created_at": datetime(2026, 12, 6, 10, 15, tzinfo=UTC),
        "is_read": True,
    },
    {
        "name": "مینا نمونه",
        "email": "mina@example.com",
        "phone": "",
        "subject": "موضوع دیگر",
        "body": "سلام، فایل اسلایدهای کارگاه آواشناسی را از کجا می‌توانم دریافت کنم؟",
        "language": "fa",
        "created_at": datetime(2026, 11, 28, 8, 0, tzinfo=UTC),
        "is_read": True,
    },
]


def find(sample):
    """Return the messages that are exactly this sample.

    Opening a message changes its read state, so that does not count. A message from the form
    has the code of an address, and a sample never has one.
    """
    content = {name: value for name, value in sample.items() if name != "is_read"}
    return ContactMessage.objects.filter(ip_hash="", **content)


def seed():
    for sample in MESSAGES:
        if not find(sample).exists():
            # "Other subject", or a service that was renamed or deleted, has no link.
            service = Service.objects.filter(title_fa=sample["subject"]).first()
            ContactMessage.objects.create(service=service, **sample)
    if not SiteSettings.load().show_contact:
        return 'the page is hidden until you turn on "show the contact page" in the site settings'
    return None


def reset():
    """Delete the samples only, never a real message or a service."""
    for sample in MESSAGES:
        find(sample).delete()
