"""Preserve uploaded originals and prepare bounded image-edit references."""
from __future__ import annotations

import math
import time
import uuid
from pathlib import Path

from PIL import Image, ImageOps

MAX_UPLOAD_BYTES = 256 * 1024 * 1024
MAX_IMAGE_PIXELS = 100_000_000
REFERENCE_MAX_PIXELS = 1024 * 1024
REFERENCE_MAX_EDGE = 1536
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


class UploadTooLarge(ValueError):
    pass


def prepare_reference_image(source):
    """Resize before RGB conversion / EXIF rotation to bound decoded memory.

    JPEG thumbnail() can use draft decoding. No full-size RGB duplicate is
    made, and the original uploaded bytes are retained in a separate file.
    """
    width, height = source.size
    original_size = (height, width) if source.getexif().get(274) in (5, 6, 7, 8) else (width, height)
    if width * height > MAX_IMAGE_PIXELS:
        raise ValueError('This image exceeds the 100-megapixel upload limit.')
    scale = min(1, REFERENCE_MAX_EDGE / max(width, height),
                math.sqrt(REFERENCE_MAX_PIXELS / (width * height)))
    size = (max(1, int(width * scale)), max(1, int(height * scale)))
    source.thumbnail(size, Image.Resampling.LANCZOS, reducing_gap=3)
    return ImageOps.exif_transpose(source).convert('RGB'), original_size


def save_upload(folder: Path, file, filename: str):
    asset_id = uuid.uuid4().hex
    staged = folder / f'{asset_id}.upload'
    working = folder / f'{asset_id}-reference.png'
    original = None
    try:
        total = 0
        with staged.open('wb') as target:
            while chunk := file.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise UploadTooLarge('Please choose an image smaller than 256 MB.')
                target.write(chunk)
        with Image.open(staged) as source:
            formats = {'JPEG': ('.jpg', 'image/jpeg'), 'PNG': ('.png', 'image/png'),
                       'WEBP': ('.webp', 'image/webp')}
            if source.format not in formats:
                raise ValueError('Choose a PNG, JPEG, or WebP image.')
            extension, media_type = formats[source.format]
            reference, (width, height) = prepare_reference_image(source)
            try:
                reference.save(working)
                working_size = reference.size
            finally:
                reference.close()
        original = folder / f'{asset_id}-original{extension}'
        staged.replace(original)
        return {'id': asset_id, 'path': str(original), 'working_path': str(working),
                'media_type': media_type, 'width': width, 'height': height,
                'working_width': working_size[0], 'working_height': working_size[1],
                'kind': 'upload', 'name': Path(filename or 'Reference image').name,
                'created_at': time.time()}
    except Exception:
        staged.unlink(missing_ok=True)
        working.unlink(missing_ok=True)
        if original is not None:
            original.unlink(missing_ok=True)
        raise
