"""Demo data of the résumé. Every person, place and event here is invented, because this
repository is public. The numbers of items and the lengths of the texts are those of the designs.
"""

from django.utils import translation

from core.models import SiteSettings

from .demo_pdf import PdfPrinterFailed, is_demo_pdf, make_pdfs
from .models import Award, Certificate, Education, Experience, ResumeProfile, Skill, Talk

INTRO = {
    "intro_fa": (
        "این رزومه نمونه است و همهٔ اطلاعات آن ساختگی است. زمینه‌های پژوهشی نمونه: "
        "زبان‌شناسی رایانشی، آواشناسی و پیکره‌های گفتاری."
    ),
    "intro_en": (
        "This is a sample résumé, and everything in it is invented. Sample research interests: "
        "computational linguistics, phonetics and speech corpora."
    ),
}


def years(jalali, gregorian):
    return {"year_jalali": jalali, "year_gregorian": gregorian}


def period(start, end=(None, None)):
    return {
        "start_year_jalali": start[0],
        "start_year_gregorian": start[1],
        "end_year_jalali": end[0],
        "end_year_gregorian": end[1],
    }


ITEMS = {
    Education: [
        {
            "degree_fa": "کارشناسی ارشد",
            "degree_en": "M.A.",
            "field_of_study_fa": "زبان‌شناسی رایانشی",
            "field_of_study_en": "Computational Linguistics",
            "university_fa": "دانشگاه نمونه",
            "university_en": "Sample University",
            "faculty_fa": "دانشکدهٔ زبان و فناوری",
            "faculty_en": "Faculty of Language and Technology",
            "thesis_title_fa": "برچسب‌زنی خودکار مکث در گفتار روزمرهٔ فارسی",
            "thesis_title_en": "Automatic Labeling of Pauses in Everyday Spoken Persian",
            **period((1404, 2025)),
        },
        {
            "degree_fa": "کارشناسی",
            "degree_en": "B.A.",
            "field_of_study_fa": "مترجمی زبان انگلیسی",
            "field_of_study_en": "English Translation",
            "university_fa": "دانشگاه نمونه",
            "university_en": "Sample University",
            "faculty_fa": "دانشکدهٔ زبان‌های خارجی",
            "faculty_en": "Faculty of Foreign Languages",
            **period((1400, 2021), (1404, 2025)),
        },
    ],
    Certificate: [
        {
            "name_fa": "دورهٔ طراحی درس زبان برای نوجوانان",
            "name_en": "Designing Language Lessons for Teenagers",
            "institution_fa": "مؤسسهٔ آموزشی نمونه",
            "institution_en": "Sample Institute of Education",
            **years(1404, 2025),
        },
        {
            "name_fa": "کارگاه ساخت پیکرهٔ گفتاری با ELAN",
            "name_en": "Building a Speech Corpus with ELAN",
            "institution_fa": "انجمن علمی نمونه",
            "institution_en": "Sample Scientific Association",
            **years(1403, 2024),
        },
        {
            "name_fa": "دورهٔ ویرایش متن‌های آموزشی",
            "name_en": "Editing Educational Texts",
            "institution_fa": "مرکز نشر نمونه",
            "institution_en": "Sample Publishing Center",
            **years(1402, 2023),
        },
    ],
    Experience: [
        {
            "kind": Experience.Kind.TEACHING,
            "title_fa": "مدرس کارگاه آواشناسی",
            "title_en": "Instructor, Phonetics Workshop",
            "place_fa": "آموزشگاه زبان نمونه",
            "place_en": "Sample Language Center",
            "description_fa": "برگزاری کارگاه‌های گروهی آواشناسی برای دانشجویان و علاقه‌مندان زبان.",
            "description_en": "Group workshops on phonetics for students and language enthusiasts.",
            **period((1404, 2025)),
        },
        # Without the English of an optional text.
        {
            "kind": Experience.Kind.TEACHING,
            "title_fa": "دستیار آموزشی درس نحو",
            "title_en": "Teaching Assistant, Syntax",
            "place_fa": "دانشگاه نمونه",
            "place_en": "Sample University",
            "description_fa": "طراحی تمرین‌های نمودار درختی و رفع اشکال دانشجویان.",
            **period((1404, 2025), (1405, 2026)),
        },
        {
            "kind": Experience.Kind.WORK,
            "title_fa": "دستیار پژوهشی پیکرهٔ گفتار",
            "title_en": "Research Assistant, Speech Corpus",
            "place_fa": "مرکز پژوهشی نمونه",
            "place_en": "Sample Research Center",
            "description_fa": "پیاده‌سازی و برچسب‌زنی گفت‌وگوهای ضبط‌شده برای یک پیکرهٔ نمونه.",
            "description_en": "Transcribing and labeling recorded talks for a sample corpus.",
            **period((1402, 2023), (1404, 2025)),
        },
    ],
    Skill: [
        *(
            {"kind": Skill.Kind.SKILL, "name_fa": persian, "name_en": english}
            for persian, english in [
                ("برچسب‌زنی پیکره", "Corpus annotation"),
                ("آوانگاری (IPA)", "Transcription (IPA)"),
                ("تحلیل آماری", "Statistical analysis"),
                ("طراحی درس", "Lesson design"),
                # Without English.
                ("ویرایش متن آموزشی", ""),
                ("Praat", "Praat"),
                ("ELAN", "ELAN"),
                ("LaTeX", "LaTeX"),
            ]
        ),
        *(
            {"kind": Skill.Kind.LANGUAGE, "name_fa": persian, "name_en": english, "level": level}
            for persian, english, level in [
                ("فارسی", "Persian", Skill.Level.NATIVE),
                ("انگلیسی", "English", Skill.Level.ADVANCED),
                ("فرانسوی", "French", Skill.Level.READING),
            ]
        ),
    ],
    Award: [
        {
            "title_fa": "جایزهٔ بهترین پوستر پژوهشی",
            "title_en": "Best Research Poster",
            "awarding_body_fa": "همایش زبان و فناوری نمونه",
            "awarding_body_en": "Sample Conference on Language and Technology",
            **years(1404, 2025),
        },
        # Without English.
        {
            "title_fa": "رتبهٔ برتر مسابقهٔ دانشجویی ترجمه",
            "awarding_body_fa": "دانشگاه نمونه",
            **years(1403, 2024),
        },
    ],
    Talk: [
        {
            "title_fa": "مکث و مرز جمله در گفتار روزمرهٔ فارسی",
            "title_en": "Pauses and Sentence Boundaries in Everyday Persian",
            "event_fa": "همایش زبان‌شناسی رایانشی نمونه",
            "event_en": "Sample Conference on Computational Linguistics",
            "location_fa": "شهر نمونه",
            "location_en": "Sample City",
            "month_jalali": 8,
            "month_gregorian": 11,
            "url": "https://example.com/talk",
            **years(1405, 2026),
        },
        # Dey starts in one Gregorian year and ends in the next.
        {
            "title_fa": "آهنگ پرسش در فارسی گفتاری",
            "title_en": "Question Intonation in Spoken Persian",
            "event_fa": "نشست دانشجویی زبان‌شناسی نمونه",
            "event_en": "Sample Student Meeting on Linguistics",
            "location_fa": "شهر نمونه",
            "location_en": "Sample City",
            "month_jalali": 10,
            "month_gregorian": 1,
            **years(1404, 2026),
        },
        # Without a month.
        {
            "title_fa": "زبان‌شناسی در زندگی روزمره",
            "title_en": "Linguistics in Daily Life",
            "event_fa": "کارگاه عمومی",
            "event_en": "Public workshop",
            "location_fa": "شهر نمونه",
            "location_en": "Sample City",
            **years(1404, 2025),
        },
    ],
}


def content_of(item):
    """Return everything a person can type in the form of an item. The order is not a part of it."""
    names = {field.name for field in item._meta.concrete_fields} - {"id", "order"}
    # The column without a language only repeats the Persian one.
    names -= {name for name in names if f"{name}_fa" in names}
    # A form saves an empty text as "", and the seed as NULL.
    return {name: getattr(item, name) or None for name in names}


def seed_items():
    for model, items in ITEMS.items():
        for values in items:
            key = {f"{name}_fa": values[f"{name}_fa"] for name in model.required_texts}
            # The titles are enough here: an edited demo item is not added a second time.
            if not model.objects.filter(**key).exists():
                model(**values).save()


def reset_items():
    """Delete the items that are exactly as they were seeded. An edited one belongs to a person."""
    for model, items in ITEMS.items():
        demo = [content_of(model(**values)) for values in items]
        for item in model.objects.all():
            if content_of(item) in demo:
                item.delete()


def is_demo_or_empty(profile, name):
    value = getattr(profile, name)
    return not value or (value == INTRO[name] if name in INTRO else is_demo_pdf(value))


def page_context():
    """Return what the sample PDF of the current language shows: the items of the demo only."""
    language = translation.get_language()
    items = {
        model.__name__.lower(): [
            item
            for item in (model(**values) for values in values_list)
            if language == "fa" or item.english_status != item.EnglishStatus.HIDDEN
        ]
        for model, values_list in ITEMS.items()
    }
    skills = items.pop("skill")
    return items | {
        "name": SiteSettings.load().display_name,
        "intro": INTRO[f"intro_{language}"],
        "skills": [item for item in skills if item.kind == Skill.Kind.SKILL],
        "languages": [item for item in skills if item.kind == Skill.Kind.LANGUAGE],
    }


def seed_profile():
    """Fill in the introduction and the files, unless a person already used one of the fields."""
    profile = ResumeProfile.load()
    if not all(is_demo_or_empty(profile, name) for name in [*INTRO, *ResumeProfile.PDF_FIELDS]):
        return "the introduction and the PDF files are already filled in, so they are skipped"
    if all(getattr(profile, name) for name in [*INTRO, *ResumeProfile.PDF_FIELDS]):
        return None

    for name, text in INTRO.items():
        setattr(profile, name, text)
    note = None
    try:
        pdfs = make_pdfs(page_context)
    except PdfPrinterFailed as error:
        # The files of an earlier run stay as they are.
        pdfs, note = {}, f"the sample PDF files are skipped, because the browser failed: {error}"
    for language, content in pdfs.items():
        field = getattr(profile, f"pdf_{language}")
        name = f"demo-resume-{language}.pdf"
        # Replace the file of an earlier run, so that copies do not pile up.
        path = field.field.generate_filename(profile, name)
        if field.storage.exists(path):
            with field.storage.open(path) as old:
                is_demo = is_demo_pdf(old)
            if is_demo:
                field.storage.delete(path)
        field.save(name, content, save=False)
    profile.save()
    return note


def reset_profile():
    profile = ResumeProfile.objects.first()
    if profile is None:
        return
    names = [*INTRO, *ResumeProfile.PDF_FIELDS]
    demo = [name for name in names if is_demo_or_empty(profile, name)]
    if demo == names:
        # The seed replaces the files, but only after the new ones are printed.
        demo = list(INTRO)
    for name in demo:
        setattr(profile, name, "")
    profile.save()


def seed():
    seed_items()
    notes = [seed_profile()]
    if not SiteSettings.load().show_resume:
        notes.append('the page is hidden until you turn on "show the résumé" in the site settings')
    return "; ".join(note for note in notes if note)


def reset():
    """Delete the demo data only. What a person wrote or uploaded in the admin is always kept."""
    reset_items()
    reset_profile()
