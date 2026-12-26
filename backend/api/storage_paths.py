"""
Where uploaded and generated files are stored.

Every name gets a random prefix, so two laptops that both save a
``DJI_0001.JPG`` on the same day never produce the same storage name. The
sync treats a storage name as the file's identity across machines (see
sync/files.py), so names must be unique everywhere, not just on one disk.
"""

import os
import uuid

from django.utils import timezone


def _unique(folder, filename):
    base = os.path.basename(filename or 'file')
    return f'{folder}/{timezone.now():%Y/%m/%d}/{uuid.uuid4().hex[:12]}-{base}'


def crop_image(instance, filename):
    return _unique('crop_images', filename)


def crop_annotated(instance, filename):
    return _unique('crop_annotated', filename)


def crop_report(instance, filename):
    return _unique('crop_reports', filename)
