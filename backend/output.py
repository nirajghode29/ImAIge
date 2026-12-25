"""Save output images, reproducible settings, and bounded display previews."""
import json
import time
from pathlib import Path

from PIL import PngImagePlugin

from .images import prepare_reference_image


def save_result(image, job, duration):
    folder = Path(job['output_dir']) / time.strftime('%Y-%m-%d')
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{time.strftime("%H%M%S")}-{job["mode"]}-{job["id"][:8]}.png'
    manifest = {k: job.get(k) for k in ['prompt', 'negative_prompt', 'seed', 'steps', 'guidance', 'mode', 'source_id', 'region_id',
                                      'model_id', 'model_family', 'model_name', 'model_path', 'expanded_prompt']}
    manifest.update(width=image.width, height=image.height,
                    model_width=job['width'], model_height=job['height'])
    region = job.get('region')
    if region:
        manifest['region'] = {'box': region['box'], 'feather': region['feather'], 'mask_path': region['mask_path']}
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text('ImAIge', json.dumps(manifest))
    image.save(path, pnginfo=metadata)
    path.with_suffix('.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    result = dict(path=str(path), width=image.width, height=image.height, duration=round(duration, 1))
    if region:
        with image.copy() as copy:
            preview, _ = prepare_reference_image(copy)
        with preview:
            preview_path = path.with_name(path.stem + '-preview.png')
            preview.save(preview_path)
            result.update(working_path=str(preview_path), working_width=preview.width,
                          working_height=preview.height, region_id=region['id'],
                          edit_region={'box': region['box'], 'feather': region['feather']})
    return result
