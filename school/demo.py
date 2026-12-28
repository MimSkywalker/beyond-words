"""Demo lessons: the two sample lessons, published, and ten more from `demo_data/`.

The texts are general linguistics. The PDF files are only drawings.
"""

import math
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

from django.core.files.base import ContentFile
from PIL import Image, ImageDraw

from core.models import FAQItem, MediaImage, SiteSettings, Topic
from core.rerender import rerender_content

from .models import Lesson, LessonAttachment
from .samples import (
    FOLDER,
    IMAGE_NAME,
    IMAGE_TEXTS,
    SAMPLE_LESSONS,
    create_lesson,
    create_sample_image,
    read_lesson,
)

DEMO_FOLDER = Path(__file__).parent / "demo_data"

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


def is_unchanged(lesson):
    """Tell whether a lesson and its questions are exactly as they were seeded."""
    values, _topic = read_lesson(folder_of(lesson.slug), lesson.slug)
    values = {"show_in_english": False} | values | publishing_of(lesson.slug)
    questions = [
        {name: getattr(item, name) for name in ["question_fa", "answer_fa"]}
        for item in lesson.questions.all()
    ]
    expected = [
        {name: texts[name] for name in ["question_fa", "answer_fa"]}
        for texts in questions_of(lesson.slug)
    ]
    return questions == expected and all(
        getattr(lesson, name) == value for name, value in values.items()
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
    # The links to newer lessons are only found now.
    rerender_content(only_with_links=True)
    if not SiteSettings.load().show_school:
        return 'the pages are hidden until you turn on "show the linguistics school"'
    return None


def reset():
    """Delete what the seed made. A lesson, topic or image that a person changed is kept."""
    for lesson in Lesson.objects.filter(slug__in=DATES):
        if is_unchanged(lesson):
            lesson.delete()
    names = {name_en: name_fa for name_fa, name_en in TOPICS}
    for topic in Topic.objects.filter(name_en__in=names, lessons=None):
        if topic.name_fa == names[topic.name_en]:
            topic.delete()
    MediaImage.objects.filter(name=IMAGE_NAME, **IMAGE_TEXTS).delete()
