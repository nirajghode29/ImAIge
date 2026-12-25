"""Download the small, local SAM selector without loading an inference model."""
import sys
from pathlib import Path

from huggingface_hub import snapshot_download

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.config import Settings

if __name__ == '__main__':
    destination = Settings().selector_path
    snapshot_download('facebook/sam2.1-hiera-tiny', local_dir=destination,
        allow_patterns=['config.json', 'preprocessor_config.json', 'processor_config.json',
                        'model.safetensors', 'README.md', 'LICENSE*'])
    print(f'Object selector ready: {destination}')
