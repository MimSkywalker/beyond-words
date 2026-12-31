"""Demo data of the core app. The contact details are fake, because this repository is public."""

import math
from datetime import UTC, datetime, timedelta
from io import BytesIO
from types import SimpleNamespace

from django.core.files.base import ContentFile
from PIL import Image, ImageDraw

from .models import Author, MediaImage, SiteSettings
from .newsletter import demo as newsletter

PHOTO_NAME = "demo-portrait.png"

SETTINGS = {
    "site_name_fa": "فاطمه ابراهیمی‌پور",
    "site_name_en": "Fateme Ebrahimipur",
    "tagline_fa": "زبان‌شناسی، پژوهش و آموزش",
    "tagline_en": "Linguistics, Research and Teaching",
    "intro_fa": (
        "دانشجوی کارشناسی ارشد زبان‌شناسی هستم. دربارهٔ نحو، معناشناسی و رابطهٔ زبان و ذهن "
        "می‌خوانم و می‌نویسم و مبانی زبان‌شناسی درس می‌دهم."
    ),
    "intro_en": (
        "I am a master's student in linguistics. I read and write about syntax, semantics and "
        "the relation between language and mind, and I teach the basics of linguistics."
    ),
    "hero_title_fa": "زبان، ==بیش== از واژه‌هاست.",
    "hero_title_en": "Language is ==more== than words.",
    "hero_subtitle_fa": "پلی میان ذهن‌ها، آینهٔ فرهنگ و پنجره‌ای رو به جهان.",
    "hero_subtitle_en": "A bridge between minds, a mirror of culture, and a window to the world.",
    "footer_text_fa": "زبان · ذهن · جامعه",
    "footer_text_en": "Language · Mind · Society",
    "email": "fateme@example.com",
    "message_email": "messages@example.com",
    "phone": "+98 000 000 0000",
    "telegram_url": "https://example.com/telegram",
    "instagram_url": "https://example.com/instagram",
    "linkedin_url": "https://example.com/linkedin",
    "google_scholar_url": "https://example.com/google-scholar",
    "researchgate_url": "https://example.com/researchgate",
    "show_resume": True,
    "show_publications": True,
    "show_school": True,
    "show_journal": True,
    "show_contact": True,
}


# The migration makes the author with only her name. These are sample texts of the design.
AUTHOR = {
    "role_fa": "پژوهشگر و مدرس زبان‌شناسی",
    "role_en": "Linguistics researcher and teacher",
    "field_and_degree_fa": "دانشجوی کارشناسی ارشد زبان‌شناسی",
    "field_and_degree_en": "M.A. student in Linguistics",
    "bio_fa": "دانشجوی کارشناسی ارشد زبان‌شناسی، علاقه‌مند به زبان‌شناسی شناختی و تحلیل گفتمان.",
    "bio_en": (
        "Master's student in linguistics, interested in cognitive linguistics and "
        "discourse analysis."
    ),
}

# The names say that these are samples, so that --reset can never delete a real image.
IMAGES = {
    "demo-vowels.png": {
        "caption_fa": "جایگاه واکه‌ها در دهان",
        "caption_en": "The place of the vowels in the mouth",
        "alt_fa": "نمودار ذوزنقه‌ای واکه‌ها با شش نقطه",
        "alt_en": "A vowel chart with six dots",
    },
    # A Persian file name, as Fateme may upload it.
    "نمونه-درخت.png": {
        "caption_fa": "نمودار درختی یک جمله",
        "caption_en": "The tree of a sentence",
        "alt_fa": "درختی که از یک گره به دو شاخه و سپس به چهار شاخه می‌رسد",
        "alt_en": "A tree that goes from one node to two branches and then to four",
    },
    # Without English texts.
    "demo-waveform.png": {
        "caption_fa": "شکل موج واژهٔ «زبان»",
        "alt_fa": "شکل موج صوتی با دو بخش بلندتر",
    },
}


# For the styleguide only. These are not saved anywhere.
CARDS = {
    "fa": [
        ("آواشناسی", "واکه‌های فارسی", "شش واکهٔ فارسی و جای هر کدام در دهان، با چند نمونه."),
        ("نحو", "درخت جمله را چطور بکشیم؟", "از گروه اسمی تا گروه فعلی، قدم به قدم."),
        ("", "معنا و کاربرد", "یک جمله در دو موقعیت، دو معنای متفاوت دارد."),
    ],
    "en": [
        ("Phonetics", "The vowels of Persian", "Six vowels and the place of each in the mouth."),
        ("Syntax", "How to draw a tree", "From noun phrase to verb phrase, step by step."),
        ("", "Meaning and use", "One sentence can mean two things in two situations."),
    ],
}


def sample_cards(language):
    """Return three cards. The first two have a picture if the demo images are there."""
    covers = [MediaImage.objects.with_name(name) for name in list(IMAGES)[:2]]
    return [
        SimpleNamespace(
            label=label,
            title=title,
            summary=summary,
            cover=cover and cover.image,
            published_at=datetime(2026, 12, 9, 12, tzinfo=UTC),
            reading_time=8,
            get_absolute_url="#",
        )
        for (label, title, summary), cover in zip(CARDS[language], [*covers, None], strict=True)
    ]


QUESTIONS = {
    "fa": [
        ("تفاوت آوا و حرف چیست؟", "حرف نشانهٔ نوشتاری است و آوا صدایی که می‌شنویم."),
        ("آیا همهٔ زبان‌ها آواهای یکسانی دارند؟", "نه. هر زبان بخشی از آواها را به کار می‌برد."),
    ],
    "en": [
        ("What is the difference between a sound and a letter?", "A letter is a written sign."),
        ("Do all languages have the same sounds?", "No. Each language uses some of them."),
    ],
}


def sample_author(language):
    names = {name: AUTHOR[f"{name}_{language}"] for name in ["role", "bio"]}
    name = SETTINGS[f"site_name_{language}"]
    return SimpleNamespace(name=name, initial=name[0], photo=None, **names)


def sample_episode(language):
    title, label = {
        "fa": ("نمونهٔ یک قسمت", "قسمت ۱"),
        "en": ("A sample episode", "Episode 1"),
    }[language]
    return SimpleNamespace(
        title=title,
        label=label,
        audio_url="https://example.com/audio.mp3",
        duration=timedelta(minutes=24, seconds=10),
        published_at=datetime(2026, 12, 7, 12, tzinfo=UTC),
        get_absolute_url="#",
    )


def sample_questions(language):
    return [
        SimpleNamespace(question=question, answer_html=f"<p>{answer}</p>")
        for question, answer in QUESTIONS[language]
    ]


def draw_vowels(draw):
    draw.polygon([(120, 80), (680, 80), (680, 420), (400, 420)], outline="#444441", width=4)
    draw.line([(260, 250), (680, 250)], fill="#BEC5CA", width=4)
    for x, y in [(120, 80), (680, 80), (260, 250), (680, 250), (400, 420), (680, 420)]:
        draw.ellipse((x - 16, y - 16, x + 16, y + 16), fill="#F0803C")


def draw_tree(draw):
    for start, ends in [
        ((400, 70), [220, 580]),
        ((220, 250), [130, 310]),
        ((580, 250), [490, 670]),
    ]:
        for x in ends:
            draw.line([start, (x, start[1] + 180)], fill="#444441", width=4)
    nodes = [(400, 70), (220, 250), (580, 250), (130, 430), (310, 430), (490, 430), (670, 430)]
    for x, y in nodes:
        box = (x - 44, y - 28, x + 44, y + 28)
        draw.rounded_rectangle(box, radius=12, fill="#F6D9C8", outline="#444441", width=3)


def draw_waveform(draw):
    draw.line([(40, 250), (760, 250)], fill="#BEC5CA", width=3)
    for x in range(40, 760, 8):
        position = (x - 40) / 720
        size = 190 * abs(math.sin(2 * math.pi * position)) * (0.55 + 0.45 * math.sin(x))
        draw.line([(x, 250 - size), (x, 250 + size)], fill="#F0803C", width=4)


DRAWINGS = dict(zip(IMAGES, [draw_vowels, draw_tree, draw_waveform], strict=True))


def make_image(name):
    image = Image.new("RGB", (800, 500), "#F8F7F4")
    DRAWINGS[name](ImageDraw.Draw(image))
    output = BytesIO()
    image.save(output, format="PNG")
    return ContentFile(output.getvalue())


def make_portrait():
    """Draw a simple figure in the palette colors."""
    image = Image.new("RGB", (800, 800), "#F6D9C8")
    draw = ImageDraw.Draw(image)
    draw.ellipse((100, 520, 700, 1120), fill="#BEC5CA")
    draw.ellipse((260, 180, 540, 500), fill="#F8F7F4")
    draw.arc((60, 60, 740, 740), start=200, end=340, fill="#F0803C", width=8)
    output = BytesIO()
    image.save(output, format="PNG")
    return ContentFile(output.getvalue())


def is_untouched(site_settings):
    """Tell whether every field still has its default value."""
    return all(
        getattr(site_settings, field.attname) in (field.get_default(), None, "")
        for field in SiteSettings._meta.concrete_fields
        if not field.primary_key
    )


def seed_images():
    for name, texts in IMAGES.items():
        if MediaImage.objects.with_name(name) is None:
            image = MediaImage(name=name, **texts)
            # Replace the file of an earlier run, so that copies do not pile up.
            field = image.image.field
            field.storage.delete(field.generate_filename(image, name))
            image.image.save(name, make_image(name))


def seed_settings():
    site_settings = SiteSettings.objects.filter(pk=1).first() or SiteSettings()
    if not is_untouched(site_settings):
        return "the settings are already filled in, so they are skipped (--reset replaces them)"

    for name, value in SETTINGS.items():
        setattr(site_settings, name, value)
    # Replace the picture of an earlier run, so that copies do not pile up.
    storage = site_settings.photo.storage
    storage.delete(site_settings.photo.field.generate_filename(site_settings, PHOTO_NAME))
    site_settings.photo.save(PHOTO_NAME, make_portrait(), save=False)
    site_settings.save()


def seed_author():
    """Fill in the profile of the default author, unless a person wrote something in it."""
    author = Author.get_default()
    if author and not any(getattr(author, name) for name in AUTHOR):
        Author.objects.filter(pk=author.pk).update(**AUTHOR)


def reset_author():
    Author.objects.filter(is_default=True, **AUTHOR).update(**dict.fromkeys(AUTHOR, ""))


def seed():
    seed_images()
    seed_author()
    newsletter.seed()
    return seed_settings()


def reset():
    """Delete the demo images, the demo newsletters and the site settings.

    The settings are deleted even if they are real: there is only one row to put the demo in.
    """
    reset_author()
    newsletter.reset()
    for name in IMAGES:
        MediaImage.objects.filter(name=name).delete()
    SiteSettings.objects.all().delete()
