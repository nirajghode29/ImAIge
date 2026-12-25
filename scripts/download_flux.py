"""Download only the distilled FLUX 3 INT8 laptop bundle (resumable)."""
import argparse
import json
import hashlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from huggingface_hub import HfApi, hf_hub_download
from huggingface_hub import hf_hub_url
from huggingface_hub.utils import build_hf_headers, get_session

REPO = 'black-forest-labs/flux-3-image-klein-comfy'
FILES = [
    'diffusion_models/flux3-image-klein-int8-convrot.safetensors',
    'text_encoders/qwen3vl_4b_int8_convrot.safetensors',
    'text_encoders/qwen3.5_9b_flux3_prompt_upsampler_w4a8.safetensors',
    'vae/flux2-vae.safetensors',
]


def download_ranges(root, name, size, revision, sha256, url=None, auth=True):
    """Bounded-memory HTTP ranges, resumable across interruptions; verify SHA256."""
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.stat().st_size == size:
        with path.open('rb') as file:
            if hashlib.file_digest(file, 'sha256').hexdigest() == sha256:
                return path
    part = path.with_suffix(path.suffix + '.part')
    state_path = path.with_suffix(path.suffix + '.parts.json')
    block_size = 32 * 1024 * 1024
    state = dict(revision=revision, size=size, block_size=block_size, done=[])
    if part.is_file() and state_path.is_file():
        saved = json.loads(state_path.read_text())
        if all(saved.get(k) == state[k] for k in ['revision', 'size', 'block_size']):
            state = saved
    if not part.exists():
        with part.open('wb') as file:
            file.truncate(size)
    lock = threading.Lock()
    url = url or hf_hub_url(REPO, name, revision=revision)

    def fetch(index):
        start, end = index * block_size, min(size, (index + 1) * block_size) - 1
        for attempt in range(5):
            try:
                headers = build_hf_headers(token=True) if auth else {}
                headers['Range'] = f'bytes={start}-{end}'
                with get_session().stream('GET', url, headers=headers, follow_redirects=True, timeout=30) as response:
                    response.raise_for_status()
                    if response.status_code != 206 or response.headers.get('content-range') != f'bytes {start}-{end}/{size}':
                        raise RuntimeError('Server did not return the requested byte range.')
                    position = start
                    with part.open('r+b') as file:
                        file.seek(start)
                        for chunk in response.iter_bytes(1024 * 1024):
                            if position + len(chunk) > end + 1:
                                raise RuntimeError('Received an oversized byte range.')
                            file.write(chunk)
                            position += len(chunk)
                    if position != end + 1:
                        raise RuntimeError('Incomplete byte range.')
                with lock:
                    state['done'].append(index)
                    temporary = state_path.with_suffix('.json.tmp')
                    temporary.write_text(json.dumps(state))
                    temporary.replace(state_path)
                    received = sum(min(block_size, size - i * block_size) for i in state['done'])
                    print(f'{name}: {received / size:.1%} ({received / 1e9:.2f}/{size / 1e9:.2f} GB)', flush=True)
                return
            except Exception:
                if attempt == 4:
                    raise
                time.sleep(min(10, 2 ** attempt))

    blocks = range((size + block_size - 1) // block_size)
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(fetch, i) for i in blocks if i not in state['done']]
        for future in as_completed(futures):
            future.result()
    print(f'Verifying SHA256: {name}', flush=True)
    with part.open('rb') as file:
        if hashlib.file_digest(file, 'sha256').hexdigest() != sha256:
            state_path.unlink(missing_ok=True)
            raise RuntimeError(f'Checksum mismatch: {name}. Re-run to download verified ranges again.')
    part.replace(path)
    state_path.unlink(missing_ok=True)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', default=r'D:\development\Models\Flux 3')
    parser.add_argument('--http-ranges', action='store_true', help='Use resumable parallel HTTP ranges if the standard downloader stalls.')
    args = parser.parse_args()
    root = Path(args.destination)
    root.mkdir(parents=True, exist_ok=True)
    info = HfApi().model_info(REPO, files_metadata=True)
    sizes = {f.rfilename: f.size for f in info.siblings}
    hashes = {f.rfilename: f.lfs.sha256 for f in info.siblings if f.lfs}
    for name in FILES:
        print(f'Downloading {name} ({sizes[name]:,} bytes)', flush=True)
        path = download_ranges(root, name, sizes[name], info.sha, hashes[name]) if args.http_ranges else Path(
            hf_hub_download(REPO, name, local_dir=root, revision=info.sha))
        if path.stat().st_size != sizes[name]:
            raise RuntimeError(f'Incomplete file: {name}. Re-run to resume.')
        print(f'Complete: {name}', flush=True)
    for name in ['README.md', 'LICENSE.md', 'NOTICE.md']:
        if name in sizes:
            hf_hub_download(REPO, name, local_dir=root, revision=info.sha)
    manifest = {'model_id': 'flux3', 'repo_id': REPO, 'revision': info.sha,
                'variant': 'distilled-int8', 'prompt_upsampler': 'w4a8',
                'files': {name: sizes[name] for name in FILES}}
    (root / 'imaige-model.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(f'FLUX 3 bundle complete: {root}', flush=True)


if __name__ == '__main__':
    main()
