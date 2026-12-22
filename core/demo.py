"""Demo data of the core app. The contact details are fake, because this repository is public."""

from io import BytesIO

from django.core.files.base import ContentFile
from PIL import Image, ImageDraw

from .models import SiteSettings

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
    "hero_title_fa": "زبان، بیش از واژه‌هاست.",
    "hero_title_en": "Language is more than words.",
    "hero_subtitle_fa": "پلی میان ذهن‌ها، آینهٔ فرهنگ و پنجره‌ای رو به جهان.",
    "hero_subtitle_en": "A bridge between minds, a mirror of culture, and a window to the world.",
    "footer_text_fa": "زبان · ذهن · جامعه",
    "footer_text_en": "Language · Mind · Society",
    "email": "fateme@example.com",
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


def seed():
    site_settings = SiteSettings.objects.filter(pk=1).first() or SiteSettings()
    if not is_untouched(site_settings):
        return "skipped, the site settings are already filled in (use --reset to replace them)"

    for name, value in SETTINGS.items():
        setattr(site_settings, name, value)
    # Replace the picture of an earlier run, so that copies do not pile up.
    storage = site_settings.photo.storage
    storage.delete(site_settings.photo.field.generate_filename(site_settings, PHOTO_NAME))
    site_settings.photo.save(PHOTO_NAME, make_portrait(), save=False)
    site_settings.save()


def reset():
    """Delete the site settings, even real ones: there is only one row to put the demo in."""
    SiteSettings.objects.all().delete()
