import jdatetime
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.utils.dates import MONTHS
from django.utils.translation import get_language, gettext
from django.utils.translation import gettext_lazy as _

from core.formatting import JALALI_MONTHS, format_month
from core.validators import validate_pdf

# The Jalali year starts in March, so the difference depends on the part of the year.
YEAR_DIFFERENCES = (621, 622)
JALALI_YEARS = range(1300, 1501)


def in_language_calendar(jalali, gregorian):
    return jalali if get_language() == "fa" else gregorian


def jalali_year_field(name, **options):
    return models.PositiveSmallIntegerField(
        name,
        validators=[MinValueValidator(JALALI_YEARS[0]), MaxValueValidator(JALALI_YEARS[-1])],
        **options,
    )


def gregorian_year_field(name, **options):
    return models.PositiveSmallIntegerField(name, **options)


def has_text(value):
    return bool((value or "").strip())


class ResumeProfile(models.Model):
    """The one row with the introduction of the page and the files to download."""

    intro = models.TextField(
        _("introduction"), blank=True, help_text=_("The text at the top of the résumé page.")
    )
    pdf_fa = models.FileField(
        _("PDF file in Persian"), upload_to="resume", blank=True, validators=[validate_pdf]
    )
    pdf_en = models.FileField(
        _("PDF file in English"),
        upload_to="resume",
        blank=True,
        validators=[validate_pdf],
        help_text=_("If it is empty, the English page offers the Persian file."),
    )

    PDF_FIELDS = ("pdf_fa", "pdf_en")

    class Meta:
        verbose_name = _("introduction and PDF")
        verbose_name_plural = _("introduction and PDF")
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="resume_only_one_profile"),
        ]

    def __str__(self):
        return gettext("introduction and PDF")

    def save(self, *args, **kwargs):
        self.pk = 1
        with transaction.atomic():
            before = self.stored_files()
            super().save(*args, **kwargs)
            replaced = before - self.stored_files()
            # A rollback, here or in the code around this, cancels the deletion too.
            # "robust" means that a problem with the old file cannot break the finished save.
            transaction.on_commit(lambda: self.delete_unused_files(replaced), robust=True)

    @classmethod
    def load(cls):
        """Return the profile, or an unsaved empty one if nothing was saved yet."""
        return cls.objects.filter(pk=1).first() or cls(pk=1)

    @classmethod
    def stored_files(cls):
        """Return the names of the files that the saved row uses."""
        rows = cls.objects.filter(pk=1).values_list(*cls.PDF_FIELDS)
        return {name for row in rows for name in row if name}

    @classmethod
    def delete_unused_files(cls, names):
        """Delete old files, so that an old résumé cannot be opened by its address any more."""
        storage = cls._meta.get_field("pdf_fa").storage
        for name in names - cls.stored_files():
            storage.delete(name)

    def pdf_for(self, language):
        """Return the file for a page and the language of that file, or nothing.

        An English page can offer the Persian file, but never the other way around.
        """
        if language == "en" and self.pdf_en:
            return self.pdf_en, "en"
        return (self.pdf_fa, "fa") if self.pdf_fa else None


class ResumeItemQuerySet(models.QuerySet):
    def visible_in(self, language):
        """Everything is visible in Persian, and only the translated items in English."""
        if language != "en":
            return self
        return self.filter(
            **{f"{name}_en__regex": r"\S" for name in self.model.required_texts},
        )


class ResumeItem(models.Model):
    """Base of every item of the résumé.

    An item needs no switch for English: it is there when all its required texts are translated.
    """

    class EnglishStatus(models.TextChoices):
        SHOWN = "shown", _("Shown")
        INCOMPLETE = "incomplete", _("Shown, but incomplete")
        HIDDEN = "hidden", _("Not shown")

    # The translated fields. Persian needs the required ones, and so does the English page.
    required_texts = ()
    optional_texts = ()

    # Set by dragging in the admin. A new item goes to the end.
    order = models.PositiveIntegerField(_("order"))

    objects = ResumeItemQuerySet.as_manager()

    class Meta:
        abstract = True
        ordering = ["order", "pk"]

    def __str__(self):
        return getattr(self, self.required_texts[0])

    def save(self, *args, **kwargs):
        if self.order is None:
            last = type(self).objects.aggregate(last=models.Max("order"))["last"]
            self.order = 0 if last is None else last + 1
        super().save(*args, **kwargs)

    @property
    def english_status(self):
        if not all(has_text(getattr(self, f"{name}_en")) for name in self.required_texts):
            return self.EnglishStatus.HIDDEN
        is_missing = any(
            has_text(getattr(self, f"{name}_fa")) and not has_text(getattr(self, f"{name}_en"))
            for name in self.optional_texts
        )
        return self.EnglishStatus.INCOMPLETE if is_missing else self.EnglishStatus.SHOWN


def check_years(errors, jalali_field, gregorian_field, jalali, gregorian):
    """Find a typing mistake: the same year in the two calendars differs by 621 or 622."""
    if None not in (jalali, gregorian) and gregorian - jalali not in YEAR_DIFFERENCES:
        errors[gregorian_field] = _(
            "The two years do not match. The Gregorian year is 621 or 622 more than the Jalali one."
        )


class YearModel(models.Model):
    """One year, written in both calendars. A year alone cannot be converted exactly."""

    year_jalali = jalali_year_field(_("Jalali year"))
    year_gregorian = gregorian_year_field(_("Gregorian year"))

    class Meta:
        abstract = True

    def clean(self):
        super().clean()
        errors = {}
        check_years(errors, "year_jalali", "year_gregorian", self.year_jalali, self.year_gregorian)
        if errors:
            raise ValidationError(errors)

    @property
    def date_text(self):
        return format_month(in_language_calendar(self.year_jalali, self.year_gregorian))


class PeriodModel(models.Model):
    """A start and an end year in both calendars. Without an end, it still goes on."""

    start_year_jalali = jalali_year_field(_("Jalali start year"))
    start_year_gregorian = gregorian_year_field(_("Gregorian start year"))
    end_year_jalali = jalali_year_field(
        _("Jalali end year"),
        null=True,
        blank=True,
        help_text=_("Leave both end years empty if it still goes on."),
    )
    end_year_gregorian = gregorian_year_field(_("Gregorian end year"), null=True, blank=True)

    class Meta:
        abstract = True

    def clean(self):
        super().clean()
        errors = {}
        for part in ("start", "end"):
            names = [f"{part}_year_jalali", f"{part}_year_gregorian"]
            check_years(errors, *names, *(getattr(self, name) for name in names))

        if (self.end_year_jalali is None) != (self.end_year_gregorian is None):
            empty = "jalali" if self.end_year_jalali is None else "gregorian"
            errors[f"end_year_{empty}"] = _("Fill in the end year in both calendars, or in none.")

        # With a wrong year, the order says nothing.
        for calendar in () if errors else ("jalali", "gregorian"):
            start = getattr(self, f"start_year_{calendar}")
            end = getattr(self, f"end_year_{calendar}")
            if None not in (start, end) and end < start:
                errors[f"end_year_{calendar}"] = _("The end cannot be before the start.")
        if errors:
            raise ValidationError(errors)

    @property
    def date_text(self):
        start = format_month(
            in_language_calendar(self.start_year_jalali, self.start_year_gregorian)
        )
        end = in_language_calendar(self.end_year_jalali, self.end_year_gregorian)
        if end is None:
            return gettext("%(start)s – present") % {"start": start}
        return gettext("%(start)s – %(end)s") % {"start": start, "end": format_month(end)}


class Education(ResumeItem, PeriodModel):
    required_texts = ("degree", "field_of_study", "university")
    optional_texts = ("faculty", "thesis_title")

    degree = models.CharField(
        _("degree"), max_length=100, help_text=_("For example: M.A. or Ph.D.")
    )
    field_of_study = models.CharField(_("field of study"), max_length=200)
    university = models.CharField(_("university"), max_length=200)
    faculty = models.CharField(_("faculty"), max_length=200, blank=True)
    thesis_title = models.CharField(_("thesis title"), max_length=300, blank=True)

    class Meta(ResumeItem.Meta):
        verbose_name = _("education item")
        verbose_name_plural = _("education")

    def __str__(self):
        return self.heading

    @property
    def heading(self):
        return gettext("%(degree)s in %(field)s") % {
            "degree": self.degree,
            "field": self.field_of_study,
        }


class Certificate(ResumeItem, YearModel):
    required_texts = ("name", "institution")

    name = models.CharField(_("certificate name"), max_length=200)
    institution = models.CharField(_("institution"), max_length=200)

    class Meta(ResumeItem.Meta):
        verbose_name = _("certificate")
        verbose_name_plural = _("certificates")


class Experience(ResumeItem, PeriodModel):
    class Kind(models.TextChoices):
        WORK = "work", _("Work")
        TEACHING = "teaching", _("Teaching")

    required_texts = ("title", "place")
    optional_texts = ("description",)

    kind = models.CharField(_("type"), max_length=10, choices=Kind.choices)
    title = models.CharField(_("job title"), max_length=200)
    place = models.CharField(_("workplace"), max_length=200)
    description = models.TextField(_("short description"), blank=True)

    class Meta(ResumeItem.Meta):
        verbose_name = _("work or teaching item")
        verbose_name_plural = _("work and teaching")


class Skill(ResumeItem):
    class Kind(models.TextChoices):
        SKILL = "skill", _("Skill")
        LANGUAGE = "language", _("Language")

    class Level(models.TextChoices):
        READING = "reading", _("Reading knowledge")
        BASIC = "basic", _("Basic")
        INTERMEDIATE = "intermediate", _("Intermediate")
        ADVANCED = "advanced", _("Advanced")
        NATIVE = "native", _("Native")

    required_texts = ("name",)

    kind = models.CharField(_("type"), max_length=10, choices=Kind.choices)
    name = models.CharField(
        _("skill or language"),
        max_length=100,
        help_text=_("Write a name such as Praat in both languages, even if it is the same."),
    )
    level = models.CharField(
        _("level"),
        max_length=15,
        choices=Level.choices,
        blank=True,
        help_text=_("Only for languages. You can leave it empty."),
    )

    class Meta(ResumeItem.Meta):
        verbose_name = _("skill or language")
        verbose_name_plural = _("skills and languages")

    def clean(self):
        super().clean()
        if self.level and self.kind == self.Kind.SKILL:
            raise ValidationError(
                {"level": _("Only a language has a level. Leave this empty for a skill.")}
            )


class Award(ResumeItem, YearModel):
    required_texts = ("title", "awarding_body")

    title = models.CharField(_("award title"), max_length=200)
    awarding_body = models.CharField(_("awarding body"), max_length=200)

    class Meta(ResumeItem.Meta):
        verbose_name = _("award")
        verbose_name_plural = _("awards")


class Talk(ResumeItem, YearModel):
    required_texts = ("title", "event")
    optional_texts = ("location",)

    title = models.CharField(_("talk title"), max_length=200)
    event = models.CharField(_("event or conference"), max_length=200)
    location = models.CharField(
        _("location"), max_length=100, blank=True, help_text=_("For example the city.")
    )
    month_jalali = models.PositiveSmallIntegerField(
        _("Jalali month"),
        null=True,
        blank=True,
        choices=list(enumerate(JALALI_MONTHS, start=1)),
        help_text=_("Leave both months empty to show only the year."),
    )
    month_gregorian = models.PositiveSmallIntegerField(
        _("Gregorian month"), null=True, blank=True, choices=list(MONTHS.items())
    )
    url = models.URLField(_("link of the event"), blank=True)

    class Meta(ResumeItem.Meta):
        verbose_name = _("talk")
        verbose_name_plural = _("conferences and talks")

    def clean(self):
        super().clean()
        months = (self.month_jalali, self.month_gregorian)
        if months == (None, None):
            return
        if None in months:
            empty = "jalali" if self.month_jalali is None else "gregorian"
            raise ValidationError(
                {f"month_{empty}": _("Choose the month in both calendars, or in none.")}
            )
        # A missing or impossible year has its own error.
        has_years = self.year_gregorian and self.year_jalali in JALALI_YEARS
        if has_years and not self.months_overlap():
            raise ValidationError(
                {
                    "month_gregorian": _(
                        "The two months do not match. Check the month and the year in both "
                        "calendars."
                    )
                }
            )

    def months_overlap(self):
        """Tell whether the two months, each with its own year, have a day in common.

        Dey, for example, starts in December of one year and ends in January of the next.
        """
        first = jdatetime.date(self.year_jalali, self.month_jalali, 1)
        last = first.replace(day=jdatetime.j_days_in_month[self.month_jalali - 1])
        days = [first.togregorian(), last.togregorian()]
        return (self.year_gregorian, self.month_gregorian) in [(d.year, d.month) for d in days]

    @property
    def date_text(self):
        return format_month(
            in_language_calendar(self.year_jalali, self.year_gregorian),
            in_language_calendar(self.month_jalali, self.month_gregorian),
        )
