"""Crop references and composite local edits into full-resolution originals."""
from __future__ import annotations

import base64
import binascii
import io
import math
import time
import uuid
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageOps

from .images import MAX_IMAGE_PIXELS, prepare_reference_image


def crop_box(size, crop):
    width, height = size
    x, y, w, h = (crop[k] for k in ('x', 'y', 'width', 'height'))
    if not all(math.isfinite(v) for v in (x, y, w, h)) or x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > 1.000001 or y + h > 1.000001:
        raise ValueError('The crop must stay inside the image.')
    left, top = round(x * width), round(y * height)
    right, bottom = min(width, round((x + w) * width)), min(height, round((y + h) * height))
    if right - left < 16 or bottom - top < 16:
        raise ValueError('Choose a crop at least 16 pixels wide and tall.')
    if not .25 <= (right - left) / (bottom - top) <= 4:
        raise ValueError('Choose a wider context around the edit. Crop ratios can range from 1:4 to 4:1.')
    return left, top, right, bottom


def open_original(path):
    with Image.open(path) as source:
        if source.width * source.height > MAX_IMAGE_PIXELS:
            raise ValueError('The original exceeds the 100-megapixel limit.')
        oriented = ImageOps.exif_transpose(source)
        try:
            mode = 'RGBA' if 'A' in oriented.getbands() or 'transparency' in oriented.info else 'RGB'
            result = oriented.convert(mode)
            if source.info.get('icc_profile'):
                result.info['icc_profile'] = source.info['icc_profile']
            return result
        finally:
            if oriented is not source:
                oriented.close()


def crop_reference(source, crop):
    with open_original(source['path']) as original:
        box = crop_box(original.size, crop)
        with original.crop(box) as patch:
            reference, _ = prepare_reference_image(patch)
    return reference, box


def decode_mask(data, size):
    if not data:
        return Image.new('L', size, 255)
    prefix = 'data:image/png;base64,'
    if not data.startswith(prefix) or len(data) > 4_000_000:
        raise ValueError('The mask must be a PNG smaller than 3 MB.')
    try:
        raw = base64.b64decode(data[len(prefix):], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError('The mask could not be read.') from exc
    try:
        with Image.open(io.BytesIO(raw)) as image:
            if image.format != 'PNG' or image.width * image.height > 2_500_000 or max(image.size) > 2048:
                raise ValueError('The mask is too large. Open the region editor and try again.')
            mask = image.convert('L').resize(size, Image.Resampling.NEAREST)
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError('The mask could not be read.') from exc
    if mask.getextrema()[1] == 0:
        mask.close()
        raise ValueError('Paint an area to edit, or select Fill crop.')
    return mask


def save_region(folder, source, crop, mask_data, feather):
    region_id = uuid.uuid4().hex
    reference_path = folder / f'{region_id}-crop.png'
    mask_path = folder / f'{region_id}-mask.png'
    try:
        reference, box = crop_reference(source, crop)
        with reference:
            with decode_mask(mask_data, reference.size) as mask:
                mask.save(mask_path)
            reference.save(reference_path)
            width, height = reference.size
        return {'id': region_id, 'kind': 'edit_region', 'source_id': source['id'],
                'source_path': source['path'], 'source_preview_path': source.get('working_path', source['path']),
                'source_width': source['width'], 'source_height': source['height'],
                'path': str(reference_path), 'mask_path': str(mask_path),
                'width': width, 'height': height, 'box': list(box), 'crop': crop,
                'feather': feather, 'created_at': time.time()}
    except Exception:
        reference_path.unlink(missing_ok=True)
        mask_path.unlink(missing_ok=True)
        raise


def blend_mask(region, size, native_scale=1):
    with Image.open(region['mask_path']) as stored:
        mask = stored.convert('L').resize(size, Image.Resampling.NEAREST)
    radius = min(region.get('feather', 0) * native_scale, min(size) / 4)
    if radius > 0:
        padding = max(1, math.ceil(radius * 3))
        padded = ImageOps.expand(mask, border=padding, fill=0)
        soft = padded.filter(ImageFilter.GaussianBlur(radius)).crop(
            (padding, padding, padding + size[0], padding + size[1]))
        # Feather inward. Multiplying by the original mask guarantees that
        # every unpainted pixel keeps its original value, including at holes.
        cutoff = min(128, soft.getextrema()[1] // 2)
        soft = soft.point([round(max(0, v - cutoff) * 255 / max(1, 255 - cutoff)) for v in range(256)])
        result = ImageChops.multiply(soft, mask)
        mask.close(); soft.close(); padded.close()
        return result
    return mask


def composite_region(patch, region, preview=False):
    if preview:
        with Image.open(region['source_preview_path']) as source:
            original, _ = prepare_reference_image(source)
        sx, sy = original.width / region['source_width'], original.height / region['source_height']
        left, top, right, bottom = region['box']
        box = (round(left * sx), round(top * sy), round(right * sx), round(bottom * sy))
    else:
        original = open_original(region['source_path'])
        box, sx, sy = tuple(region['box']), 1, 1
    size = (box[2] - box[0], box[3] - box[1])
    if min(size) < 1:
        return original
    with patch.convert(original.mode).resize(size, Image.Resampling.LANCZOS) as resized:
        with blend_mask(region, size, min(sx, sy)) as mask:
            original.paste(resized, box[:2], mask)
    return original
