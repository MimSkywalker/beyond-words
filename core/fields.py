from django.db import models
from django.db.models.fields.files import ImageFieldFile

from .images import prepare_upload


class PreparedImageFieldFile(ImageFieldFile):
    def save(self, name, content, save=True):
        content = prepare_upload(content)
        # Without a name, Django does not store the width and height of the image.
        content.name = content.name or name
        super().save(name, content, save)


class PreparedImageField(models.ImageField):
    """An image field that makes every upload smaller, upright and free of private metadata."""

    attr_class = PreparedImageFieldFile
