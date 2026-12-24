"""Items that are complete in both languages. The tests empty what they need."""

import factory
from django.core.files.uploadedfile import SimpleUploadedFile

from resume.models import Award, Certificate, Education, Experience, Skill, Talk

PDF = b"%PDF-1.4\nsample\n%%EOF\n"


def pdf_file(name="resume.pdf", content=PDF):
    return SimpleUploadedFile(name, content, content_type="application/pdf")


class YearFactory(factory.django.DjangoModelFactory):
    class Meta:
        abstract = True

    year_jalali = 1404
    year_gregorian = 2025


class PeriodFactory(factory.django.DjangoModelFactory):
    class Meta:
        abstract = True

    start_year_jalali = 1400
    start_year_gregorian = 2021
    end_year_jalali = 1404
    end_year_gregorian = 2025

    class Params:
        ongoing = factory.Trait(end_year_jalali=None, end_year_gregorian=None)


class EducationFactory(PeriodFactory):
    class Meta:
        model = Education

    degree_fa = "کارشناسی"
    degree_en = "B.A."
    field_of_study_fa = "زبان‌شناسی"
    field_of_study_en = "Linguistics"
    university_fa = "دانشگاه نمونه"
    university_en = "Sample University"
    faculty_fa = "دانشکدهٔ نمونه"
    faculty_en = "Sample Faculty"
    thesis_title_fa = "پایان‌نامهٔ نمونه"
    thesis_title_en = "Sample Thesis"


class CertificateFactory(YearFactory):
    class Meta:
        model = Certificate

    name_fa = "کارگاه نمونه"
    name_en = "Sample Workshop"
    institution_fa = "مؤسسهٔ نمونه"
    institution_en = "Sample Institute"


class ExperienceFactory(PeriodFactory):
    class Meta:
        model = Experience

    kind = Experience.Kind.TEACHING
    title_fa = "مدرس نمونه"
    title_en = "Sample Instructor"
    place_fa = "آموزشگاه نمونه"
    place_en = "Sample School"
    description_fa = "توضیح نمونه"
    description_en = "Sample description"


class SkillFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Skill

    kind = Skill.Kind.SKILL
    name_fa = "مهارت نمونه"
    name_en = "Sample Skill"

    class Params:
        language = factory.Trait(
            kind=Skill.Kind.LANGUAGE,
            name_fa="زبان نمونه",
            name_en="Sample Language",
            level=Skill.Level.ADVANCED,
        )


class AwardFactory(YearFactory):
    class Meta:
        model = Award

    title_fa = "جایزهٔ نمونه"
    title_en = "Sample Award"
    awarding_body_fa = "انجمن نمونه"
    awarding_body_en = "Sample Association"


class TalkFactory(YearFactory):
    class Meta:
        model = Talk

    title_fa = "سخنرانی نمونه"
    title_en = "Sample Talk"
    event_fa = "همایش نمونه"
    event_en = "Sample Conference"
    location_fa = "شهر نمونه"
    location_en = "Sample City"


FACTORIES = [
    EducationFactory,
    CertificateFactory,
    ExperienceFactory,
    SkillFactory,
    AwardFactory,
    TalkFactory,
]
