from django.contrib import admin

from core.admin import ContentAdmin

from .models import Article

admin.site.register(Article, ContentAdmin)
