"""The services that the site starts with. Fateme changes them in the panel afterwards.

This is the one Python file with Persian text for the real site: `seed_demo` never runs there.
"""

from django.db import migrations

# Icon, Persian title, English title, Persian description, English description.
SERVICES = [
    (
        "users",
        "تدریس خصوصی یا گروهی",
        "Private and Group Teaching",
        "کلاس‌های زبان‌شناسی به‌صورت خصوصی یا گروهی.",
        "Linguistics classes, one-to-one or in a group.",
    ),
    (
        "book-open",
        "تدریس مبانی زبان‌شناسی",
        "Foundations of Linguistics",
        "آموزش مفهوم‌های پایه، از آواشناسی و نحو تا معناشناسی.",
        "Core concepts, from phonetics and syntax to semantics.",
    ),
    (
        "clipboard-check",
        "مشاورهٔ کنکور زبان‌شناسی وزارت علوم",
        "M.A. Entrance Exam Advising",
        "مشاوره برای داوطلبان کنکور زبان‌شناسی.",
        "Advising for candidates of the linguistics entrance exam.",
    ),
    (
        "file-search",
        "مشاوره در پایان‌نامه و پژوهش",
        "Thesis and Research Advising",
        "راهنمایی دربارهٔ پایان‌نامه و کار پژوهشی در زبان‌شناسی.",
        "Guidance on theses and research work in linguistics.",
    ),
    (
        "pen-line",
        "ویرایش و ترجمهٔ متن",
        "Editing and Translation",
        "ویرایش زبانی و ساختاری و ترجمهٔ متن‌های علمی و عمومی.",
        "Language and structural editing, and translation of academic and general texts.",
    ),
    (
        "presentation",
        "سخنرانی و برگزاری کارگاه",
        "Talks and Workshops",
        "سخنرانی و کارگاه دربارهٔ موضوع‌های زبان‌شناسی.",
        "Talks and workshops on topics in linguistics.",
    ),
    (
        "handshake",
        "حل چالش‌های ارتباط سازمانی و استارتاپی",
        "Communication in Organizations and Startups",
        "بررسی زبان ارتباط در تیم‌ها و با مخاطبان.",
        "Reviewing how teams communicate, internally and with their audiences.",
    ),
    (
        "feather",
        "تحلیل زبان‌شناختی متن ادبی و هنری",
        "Linguistic Analysis of Literary and Artistic Texts",
        "بررسی ساختار، سبک و معنا در آثار ادبی و هنری.",
        "Studying structure, style and meaning in works of literature and art.",
    ),
    (
        "message-square-quote",
        "تحلیل گفتمان",
        "Discourse Analysis",
        "تحلیل متن‌ها و گفت‌وگوها در بافت اجتماعی و فرهنگی.",
        "Analyzing texts and conversations in their social and cultural context.",
    ),
]


def create_services(apps, schema_editor):
    Service = apps.get_model("contact", "Service")
    # Never add to a list that somebody has already made.
    if Service.objects.exists():
        return
    # A model in a migration has no translated fields and no `save()` of ours,
    # so every column and the order are written here.
    Service.objects.bulk_create(
        Service(
            order=order,
            icon=icon,
            title=title_fa,
            title_fa=title_fa,
            title_en=title_en,
            description=description_fa,
            description_fa=description_fa,
            description_en=description_en,
        )
        for order, (icon, title_fa, title_en, description_fa, description_en) in enumerate(SERVICES)
    )


class Migration(migrations.Migration):
    dependencies = [
        ("contact", "0001_contact"),
    ]

    operations = [
        # Going back keeps the services: Fateme may have changed them.
        migrations.RunPython(create_services, migrations.RunPython.noop),
    ]
