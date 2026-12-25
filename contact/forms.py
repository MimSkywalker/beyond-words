from django import forms
from django.utils.translation import get_language, gettext, override
from django.utils.translation import gettext_lazy as _

from core.formatting import format_digits

from .models import ContactMessage

OTHER_SUBJECT = "other"


class LongTextField(forms.CharField):
    widget = forms.Textarea

    def to_python(self, value):
        # A browser sends two characters for every new line. Count and store one.
        return super().to_python(value).replace("\r\n", "\n")

    def widget_attrs(self, widget):
        # With `maxlength`, the browser cuts a long pasted text without a word.
        # Without it, the visitor keeps the text and sees the error.
        return {}


class ContactForm(forms.ModelForm):
    subject = forms.ChoiceField(
        label=_("Subject"),
        error_messages={
            "required": _("Please select a subject."),
            # The service was deleted while the visitor was writing.
            "invalid_choice": _("Please select a subject."),
        },
    )
    # Nobody sees this field, so only a program fills it in. The name means nothing to a browser,
    # which could otherwise fill it in for a real visitor.
    more_info = forms.CharField(
        label=_("Leave this field empty"),
        required=False,
        widget=forms.TextInput(attrs={"autocomplete": "off", "tabindex": "-1"}),
    )

    # The order on the page.
    field_order = ["name", "email", "phone", "subject", "body"]

    class Meta:
        model = ContactMessage
        fields = ["name", "email", "phone", "body"]
        field_classes = {"body": LongTextField}
        labels = {
            "name": _("Full name"),
            "email": _("Email address"),
            "phone": _("Phone number"),
            "body": _("Message"),
        }
        widgets = {
            "name": forms.TextInput(attrs={"autocomplete": "name"}),
            "email": forms.EmailInput(
                attrs={"autocomplete": "email", "dir": "ltr", "placeholder": "name@example.com"}
            ),
            "phone": forms.TextInput(
                attrs={"autocomplete": "tel", "dir": "ltr", "inputmode": "tel"}
            ),
        }
        error_messages = {
            "name": {"required": _("Please enter your name.")},
            "email": {
                "required": _("Please enter your email address."),
                "invalid": _("This email address is not valid. Please check it."),
            },
            "body": {"required": _("Please write your message.")},
        }

    def __init__(self, *args, services, **kwargs):
        """`services` are the ones that the current language shows."""
        super().__init__(*args, **kwargs)
        self.services = {str(service.pk): service for service in services}
        self.fields["subject"].choices = [
            ("", _("Please select")),
            *((key, service.title) for key, service in self.services.items()),
            (OTHER_SUBJECT, _("Other subject")),
        ]
        for name in self._meta.fields:
            field = self.fields[name]
            field.error_messages["max_length"] = gettext(
                "This text is too long. The limit is %(limit)s characters."
            ) % {"limit": format_digits(field.max_length)}

    def focus_first_error(self):
        """Let the browser go to the first wrong field, without JavaScript."""
        name = next((name for name in self.fields if name in self.errors), None)
        if name:
            self.fields[name].widget.attrs["autofocus"] = True

    def get_message(self):
        """Return the message of a valid form, not saved yet."""
        message = self.save(commit=False)
        message.language = get_language()
        message.service = self.services.get(self.cleaned_data["subject"])
        # Always Persian, because Fateme reads it in the panel.
        with override("fa"):
            message.subject = (
                message.service.title_fa if message.service else gettext("Other subject")
            )
        return message
