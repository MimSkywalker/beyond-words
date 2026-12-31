from django.urls import path

from .home import HomeView
from .newsletter import views as newsletter

app_name = "core"

urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path("newsletter/", newsletter.SignUpView.as_view(), name="newsletter"),
    path(
        "newsletter/check-email/",
        newsletter.CheckEmailView.as_view(),
        name="newsletter_check_email",
    ),
    path(
        "newsletter/confirm/<str:token>/",
        newsletter.ConfirmView.as_view(),
        name="newsletter_confirm",
    ),
    path(
        "newsletter/unsubscribe/<str:token>/",
        newsletter.UnsubscribeView.as_view(),
        name="newsletter_unsubscribe",
    ),
    path(
        "newsletter/view/<uuid:public_id>/",
        newsletter.NewsletterWebView.as_view(),
        name="newsletter_web",
    ),
]
