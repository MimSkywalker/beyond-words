"""Fateme as the default author of every text. She fills in the rest of her profile in the panel.

The names are written here and not read from `locale/fa`: a translation that is not compiled
would save the wrong name.
"""

from django.db import migrations

NAME_FA = "فاطمه ابراهیمی\u200cپور"
NAME_EN = "Fateme Ebrahimipur"


def create_default_author(apps, schema_editor):
    Author = apps.get_model("core", "Author")
    if Author.objects.filter(is_default=True).exists():
        return
    # A model in a migration has no translated fields and no `save()` of ours,
    # so every column is written here.
    Author.objects.create(
        name=NAME_FA,
        name_fa=NAME_FA,
        name_en=NAME_EN,
        slug="fateme-ebrahimipur",
        is_default=True,
    )


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0005_topics_authors_questions"),
    ]

    operations = [
        # Going back keeps the author: Fateme may have changed the profile.
        migrations.RunPython(create_default_author, migrations.RunPython.noop),
    ]
