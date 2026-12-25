"""Items that are complete in both languages. The tests empty what they need."""

import factory

from contact.models import ContactMessage, Service


class ServiceFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Service

    title_fa = "خدمت نمونه"
    title_en = "Sample Service"
    description_fa = "توضیح نمونه"
    description_en = "Sample description"
    icon = Service.Icon.USERS


class ContactMessageFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ContactMessage

    name = "فرستندهٔ نمونه"
    email = "sender@example.com"
    phone = "+98 000 000 0000"
    subject = "خدمت نمونه"
    body = "متن نمونه"
    language = "fa"
