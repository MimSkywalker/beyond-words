from django.core.cache import cache
from django.db import models, transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from .fields import PreparedImageField


class SiteSettings(models.Model):
    """The one row of texts, contact details and switches that the whole site uses."""

    CACHE_KEY = "core.site_settings"
    # Each server process has its own cache. This is the longest time
    # that another process can still show the old values after a change.
    CACHE_SECONDS = 60

    site_name = models.CharField(_("site name"), max_length=100, blank=True)
    tagline = models.CharField(
        _("tagline"), max_length=200, blank=True, help_text=_("The short line under the site name.")
    )
    intro = models.TextField(_("short introduction"), blank=True)
    photo = PreparedImageField(_("photo"), upload_to="site", blank=True)
    hero_title = models.CharField(_("homepage main sentence"), max_length=200, blank=True)
    hero_subtitle = models.CharField(_("homepage second sentence"), max_length=300, blank=True)
    footer_text = models.CharField(_("footer text"), max_length=200, blank=True)

    email = models.EmailField(_("email"), blank=True)
    phone = models.CharField(_("phone"), max_length=30, blank=True)

    telegram_url = models.URLField(_("Telegram link"), blank=True)
    instagram_url = models.URLField(_("Instagram link"), blank=True)
    linkedin_url = models.URLField(_("LinkedIn link"), blank=True)
    google_scholar_url = models.URLField(_("Google Scholar link"), blank=True)
    researchgate_url = models.URLField(_("ResearchGate link"), blank=True)

    show_resume = models.BooleanField(_("show the résumé"), default=False)
    show_publications = models.BooleanField(_("show the publications"), default=False)
    show_school = models.BooleanField(_("show the linguistics school"), default=False)
    show_journal = models.BooleanField(_("show the journal"), default=False)
    show_contact = models.BooleanField(_("show the contact page"), default=False)

    class Meta:
        verbose_name = _("site settings")
        verbose_name_plural = _("site settings")
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="core_only_one_site_settings"),
        ]

    def __str__(self):
        return gettext("site settings")

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @property
    def display_name(self):
        return self.site_name or gettext("Fateme Ebrahimipur")

    @classmethod
    def load(cls):
        """Return the settings, or unsaved default ones if nothing was saved yet."""
        site_settings = cache.get(cls.CACHE_KEY)
        if site_settings is None:
            site_settings = cls.objects.filter(pk=1).first() or cls(pk=1)
            cache.set(cls.CACHE_KEY, site_settings, cls.CACHE_SECONDS)
        return site_settings


@receiver([post_save, post_delete], sender=SiteSettings)
def clear_site_settings_cache(**kwargs):
    cache.delete(SiteSettings.CACHE_KEY)
    # Again after the commit: until then, another request can put the old values back.
    transaction.on_commit(lambda: cache.delete(SiteSettings.CACHE_KEY))
