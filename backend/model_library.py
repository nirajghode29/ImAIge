"""Persistent local model profiles. Inspect files without loading a model."""
from __future__ import annotations

import json
import struct
import uuid
from pathlib import Path

from .config import ROOT, model_readiness

FLUX_FILES = [
    'diffusion_models/flux3-image-klein-int8-convrot.safetensors',
    'text_encoders/qwen3vl_4b_int8_convrot.safetensors',
    'text_encoders/qwen3.5_9b_flux3_prompt_upsampler_w4a8.safetensors',
    'vae/flux2-vae.safetensors',
]
FAMILIES = {
    'moss': dict(name='MOSS Image SFT', description='Text to imagination', modes=['generate'],
                 tag='SFT', logo='/brand/models/moss.svg', steps=30, guidance=3,
                 link='https://huggingface.co/OpenMOSS-Team/MOSS-Image-SFT'),
    'qwen': dict(name='Qwen Image Edit', description='A new take on your image', modes=['edit'],
                 tag='NF4 · 4-BIT', logo='/brand/models/qwen.svg', steps=20, guidance=4,
                 link='https://huggingface.co/ovedrive/qwen-image-edit-4bit'),
    'flux3': dict(name='FLUX 3 Image Klein', description='Create & edit · Black Forest Labs',
                  modes=['generate', 'edit'], tag='INT8', logo='/brand/models/flux3.svg',
                  steps=16, guidance=1,
                  link='https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy'),
}


def complete_safetensors(path):
    """Check header offsets and final size; partial downloads cannot look ready."""
    try:
        with path.open('rb') as file:
            header_size = struct.unpack('<Q', file.read(8))[0]
            if not 2 <= header_size <= 32 * 1024 * 1024:
                return False
            header = json.loads(file.read(header_size))
        if not isinstance(header, dict):
            return False
        offsets = [v['data_offsets'][1] for k, v in header.items() if k != '__metadata__']
        return bool(offsets) and path.stat().st_size == 8 + header_size + max(offsets)
    except (OSError, ValueError, KeyError, TypeError, struct.error):
        return False


def flux_readiness(path):
    root = Path(path)
    missing = [name for name in FLUX_FILES if not complete_safetensors(root / name)]
    upsampler = FLUX_FILES[2]
    legacy_upsampler = 'text_encoders/qwen3.5_9b_flux3_prompt_upsampler_int8_convrot.safetensors'
    if upsampler in missing and complete_safetensors(root / legacy_upsampler):
        missing.remove(upsampler)
    return dict(path=str(root), ready=not missing, missing=missing)


class ModelLibrary:
    def __init__(self, settings, store):
        self.settings, self.store = settings, store

    def profiles(self):
        state = self.store.get('state', 'model-library') or {}
        overrides = {p['id']: p for p in state.get('profiles', [])}
        defaults = [dict(id='moss', family='moss', path=self.settings.moss_path),
                    dict(id='qwen', family='qwen', path=self.settings.qwen_path),
                    dict(id='flux3', family='flux3', path=self.settings.flux_path)]
        profiles = [{**p, **overrides.pop(p['id'], {})} for p in defaults]
        return profiles + list(overrides.values())

    def runtime(self, family):
        if family != 'flux3':
            return dict(ready=True, missing=[])
        runtime = ROOT / 'app_data' / 'runtimes'
        required = [runtime / 'ComfyUI' / 'comfy' / 'ldm' / 'flux3' / 'model.py',
                    runtime / 'flux-env' / 'Scripts' / 'python.exe', runtime / 'flux-ready.json']
        missing = [str(p) for p in required if not p.is_file()]
        if not missing:
            try:
                marker = json.loads((runtime / 'flux-ready.json').read_text(encoding='utf-8'))
                if tuple(map(int, marker.get('cuda_version', '0').split('.'))) < (13, 0):
                    missing.append('CUDA 13 FLUX runtime verification')
            except (OSError, ValueError, TypeError):
                missing.append('Valid FLUX runtime verification')
        return dict(ready=not missing, missing=missing)

    def describe(self, profile):
        family = profile['family']
        definition = FAMILIES[family]
        readiness = flux_readiness(profile['path']) if family == 'flux3' else model_readiness(
            profile['path'], definition['modes'][0])
        runtime = self.runtime(family)
        return {**definition, **profile, **readiness, 'runtime_ready': runtime['ready'],
                'runtime_missing': runtime['missing'], 'builtin': profile['id'] in FAMILIES}

    def list(self):
        return [self.describe(p) for p in self.profiles()]

    def get(self, model_id, mode=None):
        profile = next((p for p in self.profiles() if p['id'] == model_id), None)
        if profile is None:
            raise ValueError('This model is not in your library. Choose another model.')
        item = self.describe(profile)
        if mode and mode not in item['modes']:
            raise ValueError(f'{item["name"]} does not support this canvas mode.')
        return item

    def save(self, family, path, name='', model_id=None):
        if family not in FAMILIES:
            raise ValueError('Choose a supported model family.')
        if any(ord(c) < 32 for c in path) or not Path(path).is_absolute() or not Path(path).is_dir():
            raise ValueError('Choose an existing local model folder using its full path.')
        profiles = self.profiles()
        if model_id:
            old = next((p for p in profiles if p['id'] == model_id), None)
            if not old or old['family'] != family:
                raise ValueError('The model family cannot be changed for an existing entry.')
        elif len(profiles) >= 30:
            raise ValueError('The library supports up to 30 local models.')
        model_id = model_id or uuid.uuid4().hex
        profile = dict(id=model_id, family=family, path=str(Path(path).resolve()),
                       name=name.strip() or FAMILIES[family]['name'])
        profiles = [p for p in profiles if p['id'] != model_id] + [profile]
        self.store.put('state', dict(id='model-library', profiles=profiles))
        return self.describe(profile)
