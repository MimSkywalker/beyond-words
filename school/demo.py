"""Demo lessons and episodes.

The lessons are the two sample lessons, published, and ten more from `demo_data/`. The episodes are
in `demo_data/episodes/`, with their logos. The texts are general linguistics, the PDF files are
only drawings, and all episodes have the same silent audio file.
"""

import math
from datetime import UTC, date, datetime, time
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db.models import Q
from django.utils.dateparse import parse_duration
from PIL import Image, ImageDraw

from core.models import FAQItem, MediaImage, SiteSettings, Topic
from core.newsletter import demo as newsletter
from core.rerender import rerender_content

from .models import Episode, Lesson, LessonAttachment
from .samples import (
    FOLDER,
    IMAGE_NAME,
    IMAGE_TEXTS,
    SAMPLE_LESSONS,
    create_lesson,
    create_sample_image,
    read_file,
    read_lesson,
)
from .silent_mp3 import silent_mp3

DEMO_FOLDER = Path(__file__).parent / "demo_data"
EPISODE_FOLDER = DEMO_FOLDER / "episodes"

# The player and the feed need a full address, so the demo audio plays only on this computer.
DEV_HOST = "http://localhost:"
AUDIO_NAME = "podcast/demo-silence.mp3"
AUDIO_SECONDS = 60
PODCAST_COVER_NAME = "demo-podcast-cover.png"

# In the order of the filter.
TOPICS = [
    ("آواشناسی", "Phonetics"),
    ("نحو", "Syntax"),
    ("معناشناسی", "Semantics"),
    ("زبان‌شناسی شناختی", "Cognitive Linguistics"),
    ("تحلیل گفتمان", "Discourse Analysis"),
    ("نظریهٔ زبان‌شناسی", "Linguistic Theory"),
]


# Colors of the palette, and tints of them for the backgrounds.
GRAY, PEACH, ORANGE = "#BEC5CA", "#F6D9C8", "#F0803C"
DARK, LIGHT, WHITE = "#444441", "#F8F7F4", "#FFFFFF"
PALE_GRAY, PALE_PEACH, PALE_BLUE = "#EBEBE9", "#F8ECE4", "#E4E8EB"
# Drawn larger and then made smaller, so that the edges are smooth.
DRAWING_SIZE, SCALE = (1200, 612), 2
# Sharp at the top of a lesson, also on a screen with double pixels.
COVER_SIZE = (1600, 816)


def circle(draw, x, y, radius, **colors):
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), **colors)


def draw_wave(draw):
    circle(draw, 600, 306, 220, fill=PEACH)
    for color, height, shift in [(DARK, 210, 0), (ORANGE, 130, 0.9)]:
        points = [
            (x, 306 - height * math.exp(-(((x - 600) / 260) ** 2)) * math.sin(x / 26 + shift))
            for x in range(0, 1201, 4)
        ]
        draw.line(points, fill=color, width=6, joint="curve")


def draw_tree(draw):
    circle(draw, 960, 560, 260, fill=GRAY)
    for start, ends in [
        ((600, 130), [400, 800]),
        ((400, 280), [290, 510]),
        ((800, 280), [690, 910]),
    ]:
        for x in ends:
            draw.line([start, (x, start[1] + 150)], fill=DARK, width=6)
    circle(draw, 600, 130, 34, fill=ORANGE)
    for x in [400, 800]:
        circle(draw, x, 280, 28, fill=WHITE, outline=DARK, width=6)
    for x in [290, 510, 690, 910]:
        circle(draw, x, 430, 18, fill=DARK)


def draw_circles(draw):
    circle(draw, 480, 306, 200, fill=PEACH)
    circle(draw, 720, 306, 200, fill=GRAY)
    circle(draw, 600, 306, 270, outline=DARK, width=4)
    circle(draw, 600, 306, 60, fill=ORANGE)


def draw_target(draw):
    circle(draw, 940, 60, 330, outline=ORANGE, width=6)
    draw.rounded_rectangle((360, 140, 840, 900), radius=240, fill=GRAY)
    for radius in [160, 115, 65]:
        circle(draw, 600, 370, radius, outline=WHITE, width=6)
    circle(draw, 600, 370, 26, fill=ORANGE)


def draw_bubbles(draw):
    draw.rounded_rectangle((270, 150, 730, 390), radius=40, fill=GRAY)
    draw.polygon([(340, 380), (340, 470), (430, 380)], fill=GRAY)
    draw.polygon([(800, 460), (880, 540), (880, 460)], fill=LIGHT, outline=ORANGE, width=6)
    draw.rounded_rectangle((520, 250, 940, 470), radius=40, fill=LIGHT, outline=ORANGE, width=6)
    for y, end in [(330, 860), (390, 760)]:
        draw.line([(600, y), (end, y)], fill=DARK, width=8)


def draw_hills(draw):
    circle(draw, 190, 560, 280, fill=GRAY)
    circle(draw, 980, 520, 380, fill=ORANGE)
    circle(draw, 800, 0, 420, outline=ORANGE, width=6)


def draw_bars(draw):
    for number, height in enumerate([40, 90, 160, 80, 210, 360, 280, 150, 320, 380, 230, 120, 190]):
        x = 230 + number * 60
        color = ORANGE if number in (5, 9) else GRAY
        box = (x, 306 - height / 2, x + 24, 306 + height / 2)
        draw.rounded_rectangle(box, radius=12, fill=color)


def draw_grid(draw):
    for row in range(3):
        for column in range(4):
            x, y = 330 + column * 140, 110 + row * 136
            color = ORANGE if (row, column) == (1, 2) else [GRAY, PEACH][(row + column) % 2]
            draw.rounded_rectangle((x, y, x + 116, y + 116), radius=16, fill=color)


COVERS = {
    "how-speech-sounds-are-made": (PALE_GRAY, draw_wave),
    "agreement-across-languages": (PALE_PEACH, draw_tree),
    "where-does-meaning-come-from": (PALE_BLUE, draw_circles),
    "metaphor-and-the-human-mind": (PALE_GRAY, draw_target),
    "how-conversation-works": (PALE_PEACH, draw_bubbles),
    "linguistics-since-saussure": (PALE_PEACH, draw_hills),
    "reading-spectrograms-with-praat": (PALE_BLUE, draw_bars),
    "what-is-a-constituent": (PALE_PEACH, draw_grid),
    "stress-and-intonation-in-persian": (PALE_PEACH, draw_grid),
    "where-to-start-with-transcription": (PALE_PEACH, draw_bubbles),
}


class ScaledDraw:
    """Draw with the coordinates of the final picture on a larger one."""

    def __init__(self, image):
        self.draw = ImageDraw.Draw(image)

    def __getattr__(self, name):
        def run(points, **options):
            for key in {"width", "radius"} & set(options):
                options[key] *= SCALE
            getattr(self.draw, name)(scale(points), **options)

        return run


def scale(points):
    return [scale(point) if isinstance(point, tuple) else point * SCALE for point in points]


def draw_picture(slug):
    background, drawing = COVERS[slug]
    image = Image.new("RGB", [side * SCALE for side in DRAWING_SIZE], background)
    drawing(ScaledDraw(image))
    return image.resize(COVER_SIZE, Image.Resampling.LANCZOS)


def as_file(image, file_format):
    output = BytesIO()
    image.save(output, format=file_format)
    return ContentFile(output.getvalue())


# From new to old. The ones without a date are drafts, and these have no cover.
DATES = {
    "how-speech-sounds-are-made": (2026, 12, 9),
    "agreement-across-languages": (2026, 12, 2),
    "where-does-meaning-come-from": (2026, 11, 28),
    "metaphor-and-the-human-mind": (2026, 11, 24),
    "how-conversation-works": (2026, 11, 17),
    "linguistics-since-saussure": (2026, 11, 10),
    "reading-spectrograms-with-praat": (2026, 11, 3),
    "what-is-a-constituent": (2026, 10, 27),
    "stress-and-intonation-in-persian": (2026, 10, 13),
    "where-to-start-with-transcription": (2026, 10, 6),
    "polysemy-in-persian-words": None,
    "phonemes-and-allophones": None,
}

# The Persian and the English title of each file. The drawing in it is the cover of the lesson.
FILES = {
    "how-speech-sounds-are-made": [
        ("جزوهٔ اندام‌های گفتار", "Handout: The Speech Organs"),
        ("جدول آواهای فارسی", ""),
    ],
    "reading-spectrograms-with-praat": [("برگهٔ تمرین طیف‌نگاشت", "Spectrogram Worksheet")],
}

# Persian question and answer, and the English ones if they are translated.
QUESTIONS = {
    "how-speech-sounds-are-made": [
        (
            "تفاوت آوا و حرف چیست؟",
            "حرف نشانهٔ نوشتاری است و آوا صدایی که می‌شنویم. در فارسی، «س»، «ص» و «ث» سه حرف "
            "متفاوت‌اند، ولی هر سه یک آوا دارند: /s/.",
            "What is the difference between a sound and a letter?",
            "A letter is a written sign, and a sound is what we hear. One sound can have "
            "many letters.",
        ),
        (
            "آیا همهٔ زبان‌ها آواهای یکسانی دارند؟",
            "نه. هر زبان بخشی از آواهای ممکن را به کار می‌برد. برای نمونه /θ/ در انگلیسی هست و "
            "در فارسی نیست.",
            "Do all languages have the same sounds?",
            "No. Each language uses some of the possible sounds. English has /θ/, for example, "
            "and Persian does not.",
        ),
        (
            "چرا به الفبای آوانگار بین‌المللی نیاز داریم؟",
            "چون خط زبان‌ها صدا را دقیق نشان نمی‌دهد. در این الفبا هر نشانه فقط **یک** آوا دارد.",
            "Why do we need the International Phonetic Alphabet?",
            "Because spelling does not show sounds exactly. In this alphabet each sign has "
            "only **one** sound.",
        ),
        (
            "برای شروع آواشناسی چه کار کنم؟",
            "با واژه‌های کوتاه شروع کنید: [[آوانگاری را از کجا آغاز کنیم؟]]",
        ),
    ],
    "agreement-across-languages": [
        ("آیا فارسی جنس دستوری دارد؟", "نه. اسم‌ها و ضمیرهای فارسی جنس دستوری ندارند."),
        ("مطابقه فقط میان نهاد و فعل است؟", "نه. در بعضی زبان‌ها صفت هم با اسم مطابقه دارد."),
        ("آیا همهٔ زبان‌ها مطابقه دارند؟", "نه. برای نمونه، فعل در چینی با نهاد تغییر نمی‌کند."),
    ],
    "where-does-meaning-come-from": [
        (
            "معناشناسی با کاربردشناسی چه فرقی دارد؟",
            "معناشناسی معنای خود واژه و جمله را بررسی می‌کند و کاربردشناسی منظور گوینده در بافت را.",
        ),
        ("نشانهٔ $\\forall$ یعنی چه؟", "این نشانه در منطق یعنی «برای هر»."),
        ("آیا معنای واژه‌ها ثابت است؟", "نه. معنای واژه‌ها با گذشت زمان عوض می‌شود."),
    ],
    "metaphor-and-the-human-mind": [
        ("هر استعاره‌ای مفهومی است؟", "نه. بعضی استعاره‌ها فقط یک تصویر تازه و شاعرانه‌اند."),
        ("استعاره‌ها در همهٔ زبان‌ها یکی‌اند؟", "بعضی بسیار رایج‌اند و بعضی به فرهنگ بستگی دارند."),
        ("مبدأ و مقصد یعنی چه؟", "مبدأ حوزهٔ ملموس است و مقصد حوزهٔ انتزاعی."),
    ],
    "linguistics-since-saussure": [
        (
            "سوسور چه چیزی را عوض کرد؟",
            "او بررسی زبان در یک دورهٔ معین را از بررسی تاریخی آن جدا کرد.",
        ),
        ("دستور زایشی یعنی چه؟", "دستوری که با قاعده‌هایی محدود، جمله‌های نامحدود می‌سازد."),
        ("امروز کدام رویکرد رایج است؟", "چند رویکرد در کنار هم به کار می‌روند."),
    ],
    "reading-spectrograms-with-praat": [
        (
            "آیا Praat رایگان است؟",
            "بله، رایگان است و روی ویندوز، مک و لینوکس کار می‌کند.",
            "Is Praat free?",
            "Yes. It is free and works on Windows, Mac and Linux.",
        ),
        (
            "چه نوع فایلی بهتر است؟",
            "فایل `WAV`، چون صدا در آن فشرده نشده است.",
            "Which kind of file is better?",
            "A `WAV` file, because the sound in it is not compressed.",
        ),
        (
            "محور عمودی چیست؟",
            "بسامد، بر حسب هرتز.",
            "What is the vertical axis?",
            "Frequency, in hertz.",
        ),
    ],
    # Episodes.
    "metaphor-in-everyday-speech": [
        (
            "برای شنیدن این قسمت باید زبان‌شناسی بلد باشم؟",
            "خیر. همهٔ مفهوم‌ها با نمونه‌های روزمره توضیح داده می‌شوند و به پیش‌زمینه نیازی نیست.",
            "Do I need to know linguistics for this episode?",
            "No. Everything is explained with examples from everyday life.",
        ),
        (
            "استعارهٔ مفهومی با استعارهٔ ادبی چه فرقی دارد؟",
            "استعارهٔ ادبی تصویری تازه می‌سازد؛ استعارهٔ مفهومی در گفتار عادی پنهان است.",
        ),
        ("منبع‌های این قسمت کدام‌اند؟", "کتاب‌های درسی زبان‌شناسی شناختی. این متن نمونه است."),
    ],
}

PODCAST = {
    "podcast_name_fa": "مدرسهٔ زبان‌شناسی",
    "podcast_name_en": "Linguistics School",
    "podcast_description_fa": (
        "گفت‌وگوهایی کوتاه دربارهٔ زبان، ذهن و جامعه، برای همهٔ علاقه‌مندان به زبان‌شناسی."
    ),
    "podcast_description_en": (
        "Short talks about language, mind and society, for everyone interested in linguistics."
    ),
    "podcast_castbox_url": "https://example.com/castbox",
    "podcast_telegram_url": "https://example.com/telegram-podcast",
}


def folder_of(slug):
    return FOLDER if slug in SAMPLE_LESSONS else DEMO_FOLDER


def publishing_of(slug):
    if DATES[slug] is None:
        return {"status": Lesson.Status.DRAFT}
    moment = datetime(*DATES[slug], 8, 30, tzinfo=UTC)
    return {"status": Lesson.Status.PUBLISHED, "published_at": moment}


def questions_of(slug):
    names = ["question_fa", "answer_fa", "question_en", "answer_en"]
    return [dict(zip(names, texts, strict=False)) for texts in QUESTIONS.get(slug, [])]


def seed_lesson(slug):
    cover = {}
    if slug in COVERS:
        cover = {"cover": save_file(Lesson, "cover", f"demo-{slug}.png", draw_picture(slug), "PNG")}
    lesson = create_lesson(folder_of(slug), slug, **publishing_of(slug), **cover)
    for texts in questions_of(slug):
        FAQItem(item=lesson, **texts).save()
    for number, (title_fa, title_en) in enumerate(FILES.get(slug, []), 1):
        attachment = LessonAttachment(lesson=lesson, title_fa=title_fa, title_en=title_en)
        name = f"demo-{slug}-{number}.pdf"
        attachment.file = save_file(LessonAttachment, "file", name, draw_picture(slug), "PDF")
        attachment.size = attachment.file.size
        attachment.save()


def save_file(model, field_name, name, picture, file_format):
    """Store a file under a fixed name, so that copies of earlier runs do not pile up."""
    field = model._meta.get_field(field_name)
    path = field.generate_filename(model(), name)
    field.storage.delete(path)
    return field.storage.save(path, as_file(picture, file_format))


def read_episode(path):
    """Return the values of the episode in this Persian file, and the English name of its topic."""
    top, text = read_file(path)
    slug = path.name.removesuffix(".fa.md")
    published_at = datetime.combine(date.fromisoformat(top["date"]), time(8, 30), UTC)
    values = {
        "slug": slug,
        "number": int(top["number"]),
        "title_fa": top["title"],
        "title_en": top["title_en"],
        "summary_fa": top["summary"],
        "body_md_fa": text,
        "duration": parse_duration(top["duration"]),
        "show_in_english": False,
        "status": Episode.Status.PUBLISHED,
        "published_at": published_at,
    }
    english = path.with_name(f"{slug}.en.md")
    if english.exists():
        english_top, text = read_file(english)
        values |= {
            "summary_en": english_top["summary"],
            "body_md_en": text,
            "show_in_english": True,
        }
    return values, top["topic_en"]


def read_episodes():
    """Return the episodes from old to new."""
    episodes = [read_episode(path) for path in EPISODE_FOLDER.glob("*.fa.md")]
    return sorted(episodes, key=lambda episode: episode[0]["number"])


def seed_audio():
    """Store the silent file, and return its address and size."""
    content = silent_mp3(AUDIO_SECONDS)
    default_storage.delete(AUDIO_NAME)
    default_storage.save(AUDIO_NAME, ContentFile(content))
    url = default_storage.url(AUDIO_NAME)
    return {
        "audio_url": f"{DEV_HOST}{settings.DEV_PORT}{url}" if url.startswith("/") else url,
        "file_size": len(content),
    }


def seed_episodes():
    audio = seed_audio()
    # The port can be another one than last time. A real episode never has this file.
    old = Episode.objects.filter(audio_url__startswith=DEV_HOST, audio_url__endswith=AUDIO_NAME)
    old.update(**audio)
    for values, topic_name in read_episodes():
        slug, number = values["slug"], values["number"]
        # A real episode can already have this address or number.
        if Episode.objects.filter(Q(slug=slug) | Q(number=number)).exists():
            continue
        picture = Image.open(EPISODE_FOLDER / f"episode-{number:02}.png")
        cover = save_file(Episode, "cover", f"demo-{slug}.png", picture, "PNG")
        topic = Topic.objects.get(slug=Topic.slug_from(topic_name))
        episode = Episode(topic=topic, cover=cover, cover_side=picture.width, **values, **audio)
        episode.save()
        for texts in questions_of(slug):
            FAQItem(item=episode, **texts).save()


def draw_podcast_cover():
    """Draw a microphone. The real cover comes from Fateme."""
    image = Image.new("RGB", (1400 * SCALE, 1400 * SCALE), PEACH)
    draw = ScaledDraw(image)
    circle(draw, 0, 1400, 480, fill=LIGHT)
    circle(draw, 1150, 1180, 65, fill=ORANGE)
    for radius in [380, 490]:
        circle(draw, 700, 600, radius, outline=ORANGE, width=10)
    draw.rounded_rectangle((570, 330, 830, 790), radius=130, fill=DARK)
    for y in [470, 550, 630]:
        draw.line([(635, y), (765, y)], fill=PEACH, width=16)
    draw.arc((470, 440, 930, 900), start=0, end=180, fill=DARK, width=26)
    draw.line([(700, 890), (700, 1060)], fill=DARK, width=26)
    draw.line([(570, 1060), (830, 1060)], fill=DARK, width=26)
    return image.resize((1400, 1400), Image.Resampling.LANCZOS)


def podcast_fields():
    return [field.attname for field in SiteSettings._meta.fields if is_podcast_text(field)]


def is_podcast_text(field):
    # The category always has a value.
    return field.name.startswith("podcast_") and not field.choices


def seed_podcast_settings():
    """Fill in the podcast, unless a person already wrote something about it."""
    site_settings = SiteSettings.objects.first()
    if site_settings is None or any(getattr(site_settings, name) for name in podcast_fields()):
        return
    for name, value in PODCAST.items():
        setattr(site_settings, name, value)
    site_settings.podcast_cover = save_file(
        SiteSettings, "podcast_cover", PODCAST_COVER_NAME, draw_podcast_cover(), "PNG"
    )
    site_settings.save()


def reset_podcast_settings():
    site_settings = SiteSettings.objects.first()
    if site_settings is None or any(
        getattr(site_settings, name) != value for name, value in PODCAST.items()
    ):
        return
    for name in podcast_fields():
        setattr(site_settings, name, "")
    site_settings.save()


def is_unchanged(lesson):
    """Tell whether a lesson and its questions are exactly as they were seeded."""
    values, _topic = read_lesson(folder_of(lesson.slug), lesson.slug)
    return has_values(lesson, {"show_in_english": False} | values | publishing_of(lesson.slug))


def has_values(item, values):
    """Tell whether a lesson or an episode has these values, and the questions of the seed."""
    questions = [
        {name: getattr(question, name) for name in ["question_fa", "answer_fa"]}
        for question in item.questions.all()
    ]
    expected = [
        {name: texts[name] for name in ["question_fa", "answer_fa"]}
        for texts in questions_of(item.slug)
    ]
    return questions == expected and all(
        getattr(item, name) == value for name, value in values.items()
    )


def seed():
    for name_fa, name_en in TOPICS:
        if not Topic.objects.filter(slug=Topic.slug_from(name_en)).exists():
            Topic(name_fa=name_fa, name_en=name_en).save()
    create_sample_image()
    # From old to new, so that a lesson exists before a newer one links to it.
    for slug in reversed(DATES):
        if not Lesson.objects.filter(slug=slug).exists():
            seed_lesson(slug)
    seed_episodes()
    seed_podcast_settings()
    newsletter.add_items()
    # The links to newer lessons are only found now.
    rerender_content(only_with_links=True)
    if not SiteSettings.load().show_school:
        return 'the pages are hidden until you turn on "show the linguistics school"'
    return None


def reset():
    """Delete what the seed made. What a person changed is kept."""
    for values, _topic in read_episodes():
        episode = Episode.objects.filter(slug=values["slug"]).first()
        if episode and has_values(episode, values):
            episode.delete()
    reset_podcast_settings()
    for lesson in Lesson.objects.filter(slug__in=DATES):
        if is_unchanged(lesson):
            lesson.delete()
    names = {name_en: name_fa for name_fa, name_en in TOPICS}
    for topic in Topic.objects.filter(name_en__in=names, lessons=None, episodes=None):
        if topic.name_fa == names[topic.name_en]:
            topic.delete()
    MediaImage.objects.filter(name=IMAGE_NAME, **IMAGE_TEXTS).delete()
