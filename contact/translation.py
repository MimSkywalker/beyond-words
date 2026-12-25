from modeltranslation.translator import translator

from core.translation import ordered_item_options

from .models import Service

translator.register(Service, ordered_item_options(Service))
