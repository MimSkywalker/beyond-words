"""The pages of the newsletter. Opening a link never changes anything, because mail programs open
links by themselves. Only the button on the page does.
"""

import logging

from django.conf import settings
from django.core import signing
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.translation import get_language
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import FormView, TemplateView

from core.client_ip import get_client_ip, hash_ip
from core.limit import allow_try
from core.models import Newsletter, SiteSettings, Subscriber
from core.sections import get_section

from .emails import email_context, newsletter_context
from .forms import NewsletterForm
from .subscribers import confirm, find_by_confirm_token, sign_up, unsubscribe

TRIES_PER_HOUR = 5
# Carries the address to the next page for a short time. It is never in a link or in a log.
COOKIE = "newsletter_address"
COOKIE_SECONDS = 600

logger = logging.getLogger(__name__)


class SignUpView(FormView):
    template_name = "newsletter/sign_up.html"
    form_class = NewsletterForm

    def post(self, request, *args, **kwargs):
        form = self.get_form()
        is_program = bool(request.POST.get("more_info", "").strip())
        if not form.is_valid() and not is_program:
            form.fields["email"].widget.attrs["autofocus"] = True
            return self.form_invalid(form)
        address = form.cleaned_data.get("email", "")
        if is_program:
            logger.warning("A newsletter sign-up with the hidden field filled in was ignored.")
        else:
            ip = get_client_ip(request)
            if not allow_try("newsletter", hash_ip(ip) if ip else "", TRIES_PER_HOUR):
                context = self.get_context_data(form=form, is_limited=True)
                return self.render_to_response(context, status=429)
            sign_up(address, get_language())
        # The same answer in every case, so that nobody learns who is a subscriber.
        response = redirect("core:newsletter_check_email")
        response.set_cookie(
            COOKIE,
            signing.dumps(address, salt=COOKIE),
            max_age=COOKIE_SECONDS,
            path=reverse("core:newsletter_check_email"),
            secure=settings.SESSION_COOKIE_SECURE,
            httponly=True,
            samesite="Lax",
        )
        return response


@method_decorator(never_cache, name="dispatch")
class CheckEmailView(TemplateView):
    template_name = "newsletter/check_email.html"

    def get_context_data(self, **kwargs):
        try:
            cookie = self.request.COOKIES.get(COOKIE, "")
            address = signing.loads(cookie, salt=COOKIE, max_age=COOKIE_SECONDS)
        except signing.BadSignature:
            address = ""
        return super().get_context_data(address=address, **kwargs)


@method_decorator(never_cache, name="dispatch")
class LinkView(TemplateView):
    """A link of an email: GET shows a button, and POST does the work and shows the result."""

    question_template = None
    done_template = None

    def is_valid(self, token):
        raise NotImplementedError

    def run(self, token):
        raise NotImplementedError

    def get(self, request, token):
        return self.answer(self.question_template, is_valid=self.is_valid(token))

    def post(self, request, token):
        return self.answer(self.done_template, is_valid=self.run(token))

    def answer(self, template, is_valid):
        # No redirect after POST: mail services accept only a direct answer.
        self.template_name = template if is_valid else "newsletter/invalid_link.html"
        context = self.get_context_data(
            show_school=get_section("school").is_enabled(SiteSettings.load())
        )
        return self.render_to_response(context, status=200 if is_valid else 404)


class ConfirmView(LinkView):
    question_template = "newsletter/confirm.html"
    done_template = "newsletter/confirmed.html"

    def is_valid(self, token):
        return find_by_confirm_token(token) is not None

    def run(self, token):
        return confirm(token)


# A mail service sends the one-click request (RFC 8058) without a cookie, so it has no CSRF token.
# The secret token in the address protects it: another site does not know it.
@method_decorator(csrf_exempt, name="dispatch")
class UnsubscribeView(LinkView):
    question_template = "newsletter/unsubscribe.html"
    done_template = "newsletter/unsubscribed.html"

    def is_valid(self, token):
        return Subscriber.objects.filter(token=token).exists()

    def run(self, token):
        return unsubscribe(token)


@method_decorator(never_cache, name="dispatch")
class NewsletterWebView(TemplateView):
    """A newsletter in the browser, without any personal link. Only the panel sees a draft."""

    template_name = "newsletter/newsletter_email.html"

    def get_context_data(self, public_id, **kwargs):
        newsletter = get_object_or_404(Newsletter, public_id=public_id, language=get_language())
        is_draft = newsletter.status == Newsletter.Status.DRAFT
        if is_draft and not self.request.user.has_perm("core.view_newsletter"):
            raise Http404("This newsletter was not sent yet.")
        return super().get_context_data(
            **email_context(newsletter.language, newsletter.subject),
            **newsletter_context(newsletter),
            **kwargs,
        )
