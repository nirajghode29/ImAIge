"""Verify FLUX imports and GPU support without loading any model weights."""
import importlib.metadata
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.flux_worker import initialize

torch, _ = initialize()
if not torch.cuda.is_available():
    raise RuntimeError('CUDA is unavailable in the FLUX runtime.')
if tuple(map(int, torch.version.cuda.split('.'))) < (13, 0):
    raise RuntimeError('FLUX INT8 kernels require CUDA 13 PyTorch. Run scripts/setup_flux.ps1.')
if torch.cuda.get_device_capability() >= (12, 0) and not any('120' in a for a in torch.cuda.get_arch_list()):
    raise RuntimeError('This CUDA PyTorch build does not support the RTX 50-series GPU.')
runtime = ROOT / 'app_data' / 'runtimes'
commit = subprocess.check_output(['git', '-C', str(runtime / 'ComfyUI'), 'rev-parse', 'HEAD'], text=True).strip()
marker = dict(comfy_commit=commit, gpu=torch.cuda.get_device_name(), cuda_version=torch.version.cuda,
              packages={name: importlib.metadata.version(name) for name in ['torch', 'comfy-kitchen', 'comfy-aimdo']})
(runtime / 'flux-ready.json').write_text(json.dumps(marker, indent=2), encoding='utf-8')
print(json.dumps(marker, indent=2))
