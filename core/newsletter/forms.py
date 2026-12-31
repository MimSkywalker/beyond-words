from django import forms
from django.utils.translation import gettext_lazy as _


class NewsletterForm(forms.Form):
    email = forms.EmailField(
        label=_("Your email address"),
        max_length=254,
        widget=forms.EmailInput(
            attrs={"autocomplete": "email", "dir": "ltr", "placeholder": _("Your email address")}
        ),
        error_messages={
            "required": _("Please enter your email address."),
            "invalid": _("This email address is not valid. Please check it."),
            "max_length": _("This email address is not valid. Please check it."),
        },
    )
    # Nobody sees this field, so only a program fills it in. See the contact form.
    more_info = forms.CharField(
        label=_("Leave this field empty"),
        required=False,
        widget=forms.TextInput(attrs={"autocomplete": "off", "tabindex": "-1"}),
    )
