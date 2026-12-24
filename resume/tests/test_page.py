import re
from html import unescape

import pytest
from django.utils import translation

from core.demo import PHOTO_NAME, make_portrait
from core.models import SiteSettings
from core.tests.test_sitemap_and_robots import read_sitemap
from resume.models import Experience, ResumeProfile, Skill

from .factories import (
    FACTORIES,
    AwardFactory,
    CertificateFactory,
    EducationFactory,
    ExperienceFactory,
    SkillFactory,
    TalkFactory,
    pdf_file,
)

pytestmark = pytest.mark.django_db

PERSIAN = re.compile(r"[\u0600-\u06FF]")
SECTIONS = {
    "education": ("Education", EducationFactory),
    "certificates": ("Certificates", CertificateFactory),
    "experience": ("Work and Teaching", ExperienceFactory),
    "skills": ("Skills and Languages", SkillFactory),
    "awards": ("Awards and Honors", AwardFactory),
    "talks": ("Conferences and Talks", TalkFactory),
}


@pytest.fixture(autouse=True)
def resume_is_on():
    SiteSettings(show_resume=True, site_name_fa="نام نمونه", site_name_en="Sample Name").save()


@pytest.fixture
def get_main(client):
    """Return the HTML inside <main>."""

    def run(language):
        response = client.get(f"/{language}/resume/")
        assert response.status_code == 200
        return re.search(r"<main.*?</main>", response.content.decode(), re.DOTALL)[0]

    return run


def get_text(html):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())


def section_names(html):
    return re.findall(r'<section [^>]*data-section="(\w+)"', html)


def headings(html):
    return [get_text(text) for text in re.findall(r"<h[1-3].*?</h[1-3]>", html, re.DOTALL)]


def section_titles(html):
    return [get_text(text) for text in re.findall(r"<h2.*?</h2>", html, re.DOTALL)]


def translate(text, language):
    with translation.override(language):
        return translation.gettext(text)


@pytest.mark.parametrize("language", ["fa", "en"])
def test_all_sections_are_in_the_order_of_the_design(get_main, language):
    for factory in FACTORIES:
        factory()
    page = get_main(language)
    assert section_names(page) == list(SECTIONS)
    assert section_titles(page) == [
        translate(title, language) for title, _factory in SECTIONS.values()
    ]
    # The publications come in phase 7.
    assert "Selected" not in page
    assert "Phase 7" not in page


@pytest.mark.parametrize("language", ["fa", "en"])
def test_empty_page_has_only_its_title(get_main, language):
    page = get_main(language)
    assert headings(page) == [translate("Résumé", language)]
    assert section_names(page) == []
    assert "<a " not in page
    assert "None" not in page


@pytest.mark.parametrize("language", ["fa", "en"])
@pytest.mark.parametrize("name", SECTIONS)
def test_only_a_section_with_items_is_rendered(get_main, name, language):
    title, factory = SECTIONS[name]
    factory()
    page = get_main(language)
    assert section_names(page) == [name]
    assert section_titles(page) == [translate(title, language)]


@pytest.mark.parametrize("name", SECTIONS)
def test_section_without_translated_items_is_not_in_english(get_main, name):
    _title, factory = SECTIONS[name]
    first = factory._meta.model.required_texts[0]
    factory(**{f"{first}_en": ""})
    assert section_names(get_main("fa")) == [name]
    english = get_main("en")
    assert headings(english) == ["Résumé"]
    assert not PERSIAN.search(english)


def test_skills_and_languages_are_separate_groups(get_main):
    SkillFactory()
    assert headings(get_main("en"))[1:] == ["Skills and Languages", "Skills"]
    SkillFactory(language=True)
    assert headings(get_main("en"))[1:] == ["Skills and Languages", "Skills", "Languages"]
    Skill.objects.filter(kind="skill").delete()
    assert headings(get_main("en"))[1:] == ["Skills and Languages", "Languages"]
    assert "Sample Language Advanced" in get_text(get_main("en"))
    assert "زبان نمونه پیشرفته" in get_text(get_main("fa"))
    Skill.objects.update(level="")
    # Without a level, the name is alone in its row.
    row = re.search(r"<li [^>]*>(?:(?!</li>).)*Sample Language.*?</li>", get_main("en"), re.DOTALL)
    assert get_text(row[0]) == "Sample Language"
    assert row[0].count("<span") == 1


def test_items_are_in_the_chosen_order(get_main):
    for number in [2, 0, 1]:
        AwardFactory(title_en=f"Award {number}", order=number)
    assert headings(get_main("en"))[2:] == ["Award 0", "Award 1", "Award 2"]


def test_persian_texts(get_main):
    EducationFactory(ongoing=True)
    ExperienceFactory(kind=Experience.Kind.WORK)
    TalkFactory(month_jalali=8, month_gregorian=11, url="https://example.com/talk")
    text = get_text(get_main("fa"))
    assert (
        "کارشناسی زبان‌شناسی ۱۴۰۰ تا اکنون دانشگاه نمونه، دانشکدهٔ نمونه "
        "عنوان پایان‌نامه: پایان‌نامهٔ نمونه"
    ) in text
    assert "مدرس نمونه کاری ۱۴۰۰ تا ۱۴۰۴ آموزشگاه نمونه توضیح نمونه" in text
    assert "سخنرانی نمونه آبان ۱۴۰۴ همایش نمونه، شهر نمونه مشاهدهٔ صفحهٔ رویداد" in text
    assert not re.search("[0-9]", text)


def test_english_texts(get_main):
    EducationFactory(ongoing=True)
    ExperienceFactory()
    TalkFactory(month_jalali=8, month_gregorian=11, url="https://example.com/talk")
    page = get_main("en")
    text = get_text(page)
    assert (
        "B.A. in Linguistics 2021 – present Sample University, Sample Faculty Thesis: Sample Thesis"
    ) in text
    assert "Sample Instructor Teaching 2021 – 2025 Sample School Sample description" in text
    assert "Sample Talk Nov 2025 Sample Conference, Sample City View event page" in text
    assert 'href="https://example.com/talk"' in page
    assert not PERSIAN.search(page)


def test_missing_optional_english_leaves_no_trace(get_main):
    EducationFactory(faculty_en="", thesis_title_en="")
    ExperienceFactory(description_en=None)
    TalkFactory(location_en="")
    ResumeProfile(intro_fa="معرفی").save()
    page = get_main("en")
    assert not PERSIAN.search(page)
    assert "Sample University<" in page
    assert "Sample Conference<" in page
    assert "Thesis" not in page
    assert "data-intro" not in page
    assert "None" not in page
    # A talk without a month has only its year, and without a link it has none.
    assert re.search(r"<p [^>]*>2025</p>", page)
    assert "View event page" not in page
    # The same page in Persian has all of them.
    assert "معرفی" in get_main("fa")
    assert re.search(r"<p [^>]*>۱۴۰۴</p>", get_main("fa"))


def test_texts_are_escaped(get_main):
    ResumeProfile(intro_en="<script>x</script>").save()
    ExperienceFactory(description_en="<b>bold</b>")
    page = get_main("en")
    assert "<script>x" not in page
    assert "<b>" not in page


# The file to download


def pdf_links(page):
    return [
        (href, language, get_text(text))
        for href, language, text in re.findall(
            r'<a href="([^"]+)" hreflang="(\w+)" download class="[^"]+">(.*?)</a>', page, re.DOTALL
        )
    ]


PERSIAN_LINK = ("/media/resume/fa.pdf", "fa", "دانلود رزومه (PDF)")
ENGLISH_LINK = ("/media/resume/en.pdf", "en", "Download résumé (PDF)")
FALLBACK_LINK = ("/media/resume/fa.pdf", "fa", "Download résumé (PDF, in Persian)")


@pytest.mark.parametrize(
    ("files", "persian_page", "english_page"),
    [
        ([], [], []),
        (["fa"], [PERSIAN_LINK], [FALLBACK_LINK]),
        (["en"], [], [ENGLISH_LINK]),
        (["fa", "en"], [PERSIAN_LINK], [ENGLISH_LINK]),
    ],
)
def test_download_link(get_main, files, persian_page, english_page):
    ResumeProfile(**{f"pdf_{name}": pdf_file(f"{name}.pdf") for name in files}).save()
    assert pdf_links(get_main("fa")) == persian_page
    assert pdf_links(get_main("en")) == english_page


# The photo


def test_photo_or_the_first_letter_of_the_name(get_main):
    assert "data-initial>ن</p>" in get_main("fa")
    assert "data-initial>S</p>" in get_main("en")
    SiteSettings.objects.get().photo.save(PHOTO_NAME, make_portrait())
    page = get_main("en")
    assert '<img src="/media/site/demo-portrait.png" alt="Sample Name"' in page
    assert "data-initial" not in page


# The switch of the section


@pytest.mark.parametrize("language", ["fa", "en"])
def test_page_is_nowhere_while_the_section_is_off(client, language):
    EducationFactory()
    assert f"/{language}/resume/" in client.get(f"/{language}/").content.decode()
    SiteSettings(show_resume=False).save()
    assert client.get(f"/{language}/resume/").status_code == 404
    assert "/resume/" not in client.get(f"/{language}/").content.decode()
    assert not [path for path in read_sitemap(client) if "resume" in path]


def test_page_is_once_in_the_sitemap_in_both_languages(client):
    # Also when nothing is translated: the English page exists anyway.
    EducationFactory(degree_en="")
    both = {"fa": "/fa/resume/", "en": "/en/resume/"}
    pages = {path: links for path, links in read_sitemap(client).items() if "resume" in path}
    assert pages == {"/fa/resume/": both, "/en/resume/": both}
    sitemap = client.get("/sitemap.xml").content.decode()
    assert sitemap.count("<loc>http://testserver/en/resume/</loc>") == 1
    page = client.get("/en/resume/").content.decode()
    assert re.findall(r'<link rel="alternate" hreflang="(\w+)" href="([^"]+)">', page) == [
        ("fa", "http://testserver/fa/resume/"),
        ("en", "http://testserver/en/resume/"),
    ]


def test_number_of_queries_does_not_grow_with_the_items(client, django_assert_max_num_queries):
    for factory in FACTORIES:
        factory.create_batch(3)
    # The settings, the profile and the six kinds of items.
    with django_assert_max_num_queries(8):
        client.get("/en/resume/")
