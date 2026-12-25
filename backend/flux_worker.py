"""Isolated FLUX 3 INT8 inference through the official ComfyUI implementation.

The prompt upsampler, prompt encoder and image transformer are staged in order.
No ComfyUI web server or third-party custom nodes are started.
"""
from __future__ import annotations

import contextlib
import gc
import json
import math
import sys
import time
import traceback
from pathlib import Path

from .worker import inference_lock, send

ROOT = Path(__file__).resolve().parents[1]


def initialize():
    sys.path.insert(0, str(ROOT / 'app_data' / 'runtimes' / 'ComfyUI'))
    import comfy.options
    comfy.options.enable_args_parsing()
    sys.argv = ['imaige-flux', '--lowvram', '--reserve-vram', '1', '--disable-pinned-memory']
    import comfy.cli_args
    from comfy.cli_args import LatentPreviewMethod
    comfy.cli_args.args.preview_method = LatentPreviewMethod.Latent2RGB
    import torch
    import comfy.model_management as mm
    import comfy.sd
    import comfy.utils
    import nodes
    from comfy_extras.nodes_flux import EmptyFlux2LatentImage
    from comfy_extras.nodes_model_advanced import ModelSamplingFlux
    from comfy_extras.nodes_textgen import TextGenerate
    from comfy_extras.nodes_edit_model import ReferenceMultiLatent
    return torch, mm


def release(mm):
    mm.unload_all_models()
    gc.collect()
    mm.soft_empty_cache()


def run(job):
    started = time.time()
    send('progress', status='loading', message='Starting FLUX 3 · INT8 laptop runtime', progress=1)
    torch, mm = initialize()
    if not torch.cuda.is_available():
        raise RuntimeError('FLUX 3 requires your NVIDIA CUDA GPU.')
    import numpy as np
    from PIL import Image
    import comfy.sd
    import comfy.utils
    import nodes
    import latent_preview
    from comfy_extras.nodes_flux import EmptyFlux2LatentImage
    from comfy_extras.nodes_model_advanced import ModelSamplingFlux
    from comfy_extras.nodes_textgen import TextGenerate
    from comfy_extras.nodes_edit_model import ReferenceMultiLatent
    from .images import prepare_reference_image

    root = Path(job['model_path'])
    source = None
    if job['mode'] == 'edit':
        with Image.open(job['source_path']) as image:
            prepared, _ = prepare_reference_image(image)
        with prepared:
            source = torch.from_numpy(np.asarray(prepared.convert('RGB')).copy()).float().div_(255).unsqueeze(0)

    def load_clip(name):
        return comfy.sd.load_clip(ckpt_paths=[str(root / 'text_encoders' / name)],
            embedding_directory=[], clip_type=comfy.sd.CLIPType.FLUX3,
            model_options={'load_device': mm.get_torch_device(), 'offload_device': torch.device('cpu'),
                           'dtype': torch.bfloat16})

    with torch.inference_mode():
        upsampler_name = 'qwen3.5_9b_flux3_prompt_upsampler_w4a8.safetensors'
        from .model_library import complete_safetensors
        if not complete_safetensors(root / 'text_encoders' / upsampler_name):
            upsampler_name = 'qwen3.5_9b_flux3_prompt_upsampler_int8_convrot.safetensors'
        send('progress', status='loading', message='Loading FLUX prompt expansion model · quantized', progress=2)
        upsampler = load_clip(upsampler_name)
        prompts = json.loads((ROOT / 'backend' / 'flux-system-prompts.json').read_text(encoding='utf-8'))
        instruction = job['prompt']
        if source is not None:
            instruction = 'Reference images follow in order (the first image, the second image, ...).\nUser request: ' + instruction + '\nOutput the caption.'
        send('progress', status='encoding', message='Expanding your idea into a scene caption', progress=4)
        caption = TextGenerate.execute(clip=upsampler, prompt=instruction, max_length=3584,
            sampling_mode={'sampling_mode': 'off'}, image=source, thinking=False,
            use_default_template=True, mtp='off', system_prompt=prompts[job['mode']])[0]
        if not caption.strip():
            raise RuntimeError('FLUX prompt expansion returned an empty caption. Try again.')
        job['expanded_prompt'] = caption
        del upsampler
        release(mm)
        send('progress', status='loading', message='Prompt expansion model released · loading FLUX text encoder', progress=6)
        clip = load_clip('qwen3vl_4b_int8_convrot.safetensors')
        positive = clip.encode_from_tokens_scheduled(clip.tokenize(caption))
        negative = clip.encode_from_tokens_scheduled(clip.tokenize(''))
        del clip
        release(mm)
        send('progress', status='loading', message='Text encoder released · preparing FLUX canvas', progress=8)
        vae = comfy.sd.VAE(sd=comfy.utils.load_torch_file(str(root / 'vae' / 'flux2-vae.safetensors')))
        if source is not None:
            positive, negative, _ = ReferenceMultiLatent.execute(positive=positive, negative=negative,
                vae=vae, resolution={'resolution': 'keep resolution'}, images={'image0': source})
        release(mm)
        model = comfy.sd.load_diffusion_model(str(root / 'diffusion_models' / 'flux3-image-klein-int8-convrot.safetensors'))
        # BFL distilled workflow: alpha=16, Euler/simple, CFG=1, 16 steps.
        shift = math.log(16)
        model = ModelSamplingFlux().patch(model, shift, shift, job['width'], job['height'])[0]
        latent = EmptyFlux2LatentImage.execute(job['width'], job['height'], batch_size=1)[0]
        previewer = latent_preview.get_previewer(model.load_device, model.model.latent_format)
        preview_enabled = bool(job.get('preview_every')) and previewer is not None

        def callback(step, x0, x, total_steps):
            nonlocal preview_enabled
            step += 1
            send('progress', status='running', step=step, total=total_steps,
                 progress=10 + round(85 * step / total_steps),
                 message=f'FLUX 3 · refining step {step} of {total_steps}')
            if preview_enabled and (step == 1 or step % job['preview_every'] == 0):
                try:
                    preview = previewer.decode_latent_to_preview(x0)
                    if job.get('region'):
                        from .regions import composite_region
                        preview = composite_region(preview, job['region'], preview=True)
                    preview.thumbnail((768, 768))
                    name = f'{job["id"]}-{step}.jpg'
                    preview.save(Path(job['preview_dir']) / name, quality=85)
                    send('preview', preview=name, preview_step=step)
                except Exception as exc:
                    traceback.print_exc()
                    preview_enabled = False
                    send('progress', preview_warning=f'Live FLUX preview unavailable: {exc}')

        noise = comfy.sample.prepare_noise(latent['samples'], job['seed'])
        send('progress', status='running', message='Rendering with FLUX 3 · INT8', progress=10)
        samples = comfy.sample.sample(model, noise, job['steps'], 1, 'euler', 'simple',
            positive, negative, latent['samples'], denoise=1.0, callback=callback,
            disable_pbar=True, seed=job['seed'])
        del model, noise, positive, negative
        release(mm)
        send('progress', status='decoding', message='Image model released · decoding your image', progress=96)
        decoded = vae.decode(samples)[0].clamp(0, 1).mul(255).byte().cpu().numpy()
        image = Image.fromarray(decoded)
    if job.get('region'):
        from .regions import composite_region
        send('progress', status='compositing', message='Blending into your full-resolution original', progress=97)
        image = composite_region(image, job['region'])
    from .output import save_result
    send('result', **save_result(image, job, time.time() - started))


if __name__ == '__main__':
    job = json.loads(sys.stdin.readline())
    try:
        with inference_lock(), contextlib.redirect_stdout(sys.stderr):
            run(job)
    except Exception as exc:
        traceback.print_exc(file=sys.stderr)
        message = str(exc)
        if 'out of memory' in message.lower():
            message = 'GPU memory ran out. Try a 512 or 768 px canvas. FLUX has been unloaded.'
        send('error', message=message)
        sys.exit(1)
