from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Settings:
    moss_path: str = os.getenv('IMAIGE_MOSS_PATH', r'D:\development\Models\Moss Image')
    qwen_path: str = os.getenv('IMAIGE_QWEN_PATH', r'D:\development\Models\Qwen Image Edit 4bit')
    flux_path: str = os.getenv('IMAIGE_FLUX_PATH', r'D:\development\Models\Flux 3')
    data_dir: Path = Path(os.getenv('IMAIGE_DATA_DIR', str(ROOT / 'app_data')))
    output_dir: Path = Path(os.getenv('IMAIGE_OUTPUT_DIR', str(ROOT / 'outputs')))
    selector_path: str = os.getenv('IMAIGE_SELECTOR_PATH', str(ROOT / 'app_data' / 'models' / 'sam2.1-hiera-tiny'))

    def prepare(self):
        self.data_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / 'uploads').mkdir(exist_ok=True)
        (self.data_dir / 'previews').mkdir(exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)


def model_readiness(path: str, mode: str) -> dict:
    """Check referenced shards on every refresh, including downloads completed later."""
    root = Path(path)
    missing = []
    required = ['model_index.json', 'scheduler/scheduler_config.json',
                'transformer/config.json', 'text_encoder/config.json',
                'vae/config.json', 'tokenizer/tokenizer_config.json']
    required += ['pipeline_moss_image.py'] if mode == 'generate' else ['processor/preprocessor_config.json']
    for name in required:
        if not (root / name).is_file():
            missing.append(name)
    for component in ['transformer', 'text_encoder', 'vae']:
        folder = root / component
        indexes = list(folder.glob('*.safetensors.index.json'))
        if indexes:
            try:
                for index in indexes:
                    names = set(json.loads(index.read_text())['weight_map'].values())
                    missing.extend(f'{component}/{name}' for name in names
                                   if not (folder / name).is_file() or (folder / name).stat().st_size < 1024)
            except (ValueError, KeyError, OSError):
                missing.append(f'{component}/valid weight index')
        elif not any(p.stat().st_size > 1024 for p in folder.glob('*.safetensors')):
            missing.append(f'{component}/*.safetensors')
    return {'path': str(root), 'ready': not missing, 'missing': sorted(set(missing))}
