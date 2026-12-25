"""Isolated local inference. stdout is JSON events; diagnostics go to stderr."""
from __future__ import annotations

import contextlib
import gc
import importlib.util
import json
import sys
import time
import traceback
import os
from pathlib import Path

CHANNEL = sys.stdout


@contextlib.contextmanager
def inference_lock():
    """Also exclude inference launched by another instance of this application."""
    path = Path(__file__).resolve().parents[1] / 'app_data' / 'gpu.lock'
    path.parent.mkdir(exist_ok=True)
    with path.open('a+b') as lock:
        lock.seek(0)
        if not lock.read(1):
            lock.write(b'0')
            lock.flush()
        if os.name == 'nt':
            import msvcrt
            while True:
                try:
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    send('progress', status='queued', message='Another studio instance is using the GPU')
                    time.sleep(.5)
            try:
                yield
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def send(event, **payload):
    print(json.dumps({'event': event, **payload}), file=CHANNEL, flush=True)


def release(torch):
    gc.collect()
    torch.cuda.empty_cache()


def load_moss(job, torch):
    """Stage the 9B prompt encoder separately from the 5B image transformer.

    Only the prompt encoder is quantized at runtime. Releasing it before the
    image transformer loads keeps both VRAM and RAM within laptop limits.
    The downloaded checkpoint and its pipeline code are never modified.
    """
    from transformers import AutoModel, AutoTokenizer, BitsAndBytesConfig
    from diffusers import AutoencoderKLFlux2
    root = Path(job.get('model_path') or job['moss_path'])
    spec = importlib.util.spec_from_file_location('imaige_local_moss', root / 'pipeline_moss_image.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    send('progress', status='loading', message='Loading MOSS prompt encoder · 4-bit', progress=2)
    encoder = AutoModel.from_pretrained(root / 'text_encoder', local_files_only=True,
        torch_dtype=torch.bfloat16, device_map={'': 0}, low_cpu_mem_usage=True,
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4',
            bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True)).eval()
    tokenizer = AutoTokenizer.from_pretrained(root / 'tokenizer', local_files_only=True)
    encoding_pipe = module.MOSSImagePipeline(None, module.MOSSImageScheduler(), encoder, tokenizer, None)
    send('progress', status='encoding', message='Reading your prompt', progress=5)
    embeds, mask = encoding_pipe.encode_prompt(job['prompt'], max_sequence_length=1024)
    negative, negative_mask = encoding_pipe.encode_prompt(job.get('negative_prompt') or '', max_sequence_length=1024)
    conditioning = dict(prompt_embeds=embeds.cpu(), prompt_attention_mask=mask.cpu(),
        negative_prompt_embeds=negative.cpu(), negative_prompt_attention_mask=negative_mask.cpu())
    del encoding_pipe, encoder, tokenizer, embeds, mask, negative, negative_mask
    release(torch)
    send('progress', status='loading', message='Prompt encoder released · loading MOSS image model', progress=8)
    transformer = module.MOSSImageTransformer.from_pretrained(root / 'transformer',
        torch_dtype=torch.bfloat16, local_files_only=True, low_cpu_mem_usage=True).eval()
    vae = AutoencoderKLFlux2.from_pretrained(root / 'vae', torch_dtype=torch.float32,
        local_files_only=True, low_cpu_mem_usage=True).eval()
    pipe = module.MOSSImagePipeline(transformer, module.MOSSImageScheduler(), None, None, vae)
    pipe.enable_model_cpu_offload()
    return pipe, conditioning


def decode_preview(pipe, latents, job, torch):
    """Decode the actual in-flight latent, resized for an inexpensive preview."""
    import torch.nn.functional as F
    z = latents.detach()
    if job['mode'] == 'generate':
        z = z.to(dtype=pipe.vae.dtype)
        bn = pipe.vae.bn
        z = z * (bn.running_var.to(z) + pipe.vae.config.batch_norm_eps).sqrt().view(1, -1, 1, 1) + bn.running_mean.to(z).view(1, -1, 1, 1)
        b, c, h, w = z.shape
        z = z.reshape(b, c // 4, 2, 2, h, w).permute(0, 1, 4, 2, 5, 3).reshape(b, c // 4, h * 2, w * 2)
        h, w = z.shape[-2:]
        scale = min(1, 64 / max(h, w))
        z = F.interpolate(z, size=(max(2, round(h * scale)), max(2, round(w * scale))), mode='nearest')
        decoded = pipe.vae.decode(z, return_dict=False)[0].clamp(-1, 1)
    else:
        z = pipe._unpack_latents(z, job['height'], job['width'], pipe.vae_scale_factor).to(pipe.vae.dtype)
        mean = torch.tensor(pipe.vae.config.latents_mean, device=z.device, dtype=z.dtype).view(1, -1, 1, 1, 1)
        std = torch.tensor(pipe.vae.config.latents_std, device=z.device, dtype=z.dtype).view(1, -1, 1, 1, 1)
        z = z * std + mean
        _, _, frames, h, w = z.shape
        scale = min(1, 64 / max(h, w))
        z = F.interpolate(z, size=(frames, max(2, round(h * scale)), max(2, round(w * scale))), mode='nearest')
        decoded = pipe.vae.decode(z, return_dict=False)[0][:, :, 0]
    return pipe.image_processor.postprocess(decoded, output_type='pil')[0]


def run(job):
    import torch
    from PIL import Image
    if not torch.cuda.is_available():
        raise RuntimeError('CUDA is unavailable. Run setup.ps1 to install the CUDA build of PyTorch, then restart.')
    if (12, 0) <= torch.cuda.get_device_capability() and not any('120' in a for a in torch.cuda.get_arch_list()):
        raise RuntimeError('This PyTorch build does not support your RTX 50-series GPU. Install the CUDA 12.8+ build using setup.ps1.')
    started = time.time()
    if job['mode'] == 'generate':
        pipe, inputs = load_moss(job, torch)
        inputs.update(height=job['height'], width=job['width'], guidance_scale=job['guidance'])
    else:
        from diffusers import QwenImageEditPipeline
        send('progress', status='loading', message='Loading Qwen Image Edit · NF4', progress=3)
        pipe = QwenImageEditPipeline.from_pretrained(job.get('model_path') or job['qwen_path'],
            torch_dtype=torch.bfloat16, local_files_only=True, low_cpu_mem_usage=True)
        pipe.enable_model_cpu_offload()
        from .images import prepare_reference_image
        with Image.open(job['source_path']) as source:
            source_image, _ = prepare_reference_image(source)
        inputs = dict(image=source_image, prompt=job['prompt'], height=job['height'], width=job['width'],
                      true_cfg_scale=job['guidance'], negative_prompt=job.get('negative_prompt') or ' ')
    if hasattr(pipe.vae, 'enable_tiling'):
        pipe.vae.enable_tiling()
    original_step = pipe.scheduler.step
    step = 0
    preview_enabled = job.get('preview_every', 5) > 0

    def step_with_progress(*args, **kwargs):
        nonlocal step, preview_enabled
        result = original_step(*args, **kwargs)
        step += 1
        send('progress', status='running', step=step, total=job['steps'],
             progress=10 + round(85 * step / job['steps']), message=f'Refining your image · step {step} of {job["steps"]}')
        if preview_enabled and (step == 1 or step % job['preview_every'] == 0):
            try:
                latent = result[0] if isinstance(result, tuple) else result.prev_sample
                preview = decode_preview(pipe, latent, job, torch)
                if job.get('region'):
                    from .regions import composite_region
                    preview = composite_region(preview, job['region'], preview=True)
                name = f'{job["id"]}-{step}.jpg'
                preview.save(Path(job['preview_dir']) / name, quality=80)
                send('preview', preview=name, preview_step=step)
            except Exception as exc:
                # Previews are optional: a failed decode must not discard inference.
                traceback.print_exc()
                preview_enabled = False
                send('progress', preview_warning=f'Live preview unavailable: {exc}. Step progress continues.')
                torch.cuda.empty_cache()
        if step == job['steps']:
            send('progress', status='decoding', message='Adding the final details', progress=96)
        return result

    pipe.scheduler.step = step_with_progress
    pipe.set_progress_bar_config(disable=True)
    send('progress', status='encoding', message='Preparing the canvas', progress=10)
    with torch.inference_mode():
        image = pipe(**inputs, num_inference_steps=job['steps'],
                     generator=torch.Generator('cpu').manual_seed(job['seed'])).images[0]
    region = job.get('region')
    if region:
        from .regions import composite_region
        send('progress', status='compositing', message='Blending the edit into your full-resolution original', progress=97)
        image = composite_region(image, region)
    from .output import save_result
    result = save_result(image, job, time.time() - started)
    send('result', **result)


if __name__ == '__main__':
    job = json.loads(sys.stdin.readline())
    try:
        with inference_lock(), contextlib.redirect_stdout(sys.stderr):
            run(job)
    except Exception as exc:
        traceback.print_exc(file=sys.stderr)
        message = str(exc)
        if 'out of memory' in message.lower():
            message = 'GPU memory ran out. Close other GPU apps and try a smaller canvas. The model has been unloaded.'
        send('error', message=message)
        sys.exit(1)
