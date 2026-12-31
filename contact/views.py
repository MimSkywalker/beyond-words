import logging

from django.shortcuts import redirect
from django.urls import reverse
from django.utils.functional import cached_property
from django.utils.translation import get_language
from django.views.generic import FormView

from core.client_ip import get_client_ip, hash_ip
from core.views import SectionMixin

from .forms import ContactForm
from .limit import save_within_limit
from .models import Service
from .notification import send_notification

logger = logging.getLogger(__name__)


class ContactView(SectionMixin, FormView):
    """The services, the contact form and the contact details. It works without JavaScript."""

    section_key = "contact"
    template_name = "contact/contact.html"
    form_class = ContactForm

    @cached_property
    def services(self):
        return list(Service.objects.visible_in(get_language()))

    def get_form_kwargs(self):
        return super().get_form_kwargs() | {"services": self.services}

    def get_context_data(self, **kwargs):
        is_sent = self.request.method != "POST" and "sent" in self.request.GET
        return super().get_context_data(services=self.services, is_sent=is_sent, **kwargs)

    def get_success_url(self):
        # A redirect, so that a refresh never sends the message again.
        # The browser goes to the part of the page with the success message.
        return f"{reverse('contact:index')}?sent=1#message"

    def post(self, request, *args, **kwargs):
        if request.POST.get("more_info", "").strip():
            # Look the same as a real success, so that the program learns nothing.
            logger.warning("A contact message with the hidden field filled in was not saved.")
            return redirect(self.get_success_url())
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        message = form.get_message()
        ip = get_client_ip(self.request)
        message.ip_hash = hash_ip(ip) if ip else ""
        if not save_within_limit(message):
            context = self.get_context_data(form=form, is_limited=True)
            return self.render_to_response(context, status=429)
        # The message is saved and the lock is free, so a slow mail server holds up nobody else.
        panel_url = reverse("admin:contact_contactmessage_change", args=[message.pk])
        send_notification(message, self.request.build_absolute_uri(panel_url))
        return super().form_valid(form)

    def form_invalid(self, form):
        form.focus_first_error()
        return super().form_invalid(form)
