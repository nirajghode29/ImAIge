"""Fetch the three official CUDA 13 wheels with resumable, verified transfers."""
import re
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit, parse_qs

from huggingface_hub.utils import get_session
from download_flux import download_ranges

ROOT = Path(__file__).resolve().parents[1] / 'app_data' / 'runtimes' / 'wheels'

if __name__ == '__main__':
    session = get_session()
    for package, version in [('torch', '2.11.0'), ('torchvision', '0.26.0'), ('torchaudio', '2.11.0')]:
        filename = f'{package}-{version}+cu130-cp311-cp311-win_amd64.whl'
        index = f'https://download.pytorch.org/whl/cu130/{package}/'
        response = session.get(index, timeout=30)
        response.raise_for_status()
        links = re.findall(r'href="([^"]+)"', response.text)
        selected = next(link for link in links if unquote(urlsplit(link).path).endswith('/' + filename))
        parts = urlsplit(urljoin(index, selected))
        checksum = parse_qs(parts.fragment)['sha256'][0]
        if parts.hostname not in ['download.pytorch.org', 'download-r2.pytorch.org']:
            raise RuntimeError('Unexpected PyTorch wheel host.')
        url = urlunsplit(parts._replace(fragment=''))
        with session.stream('GET', url, headers={'Range': 'bytes=0-0'}, timeout=30, follow_redirects=True) as probe:
            probe.raise_for_status()
            size = int(probe.headers['content-range'].split('/')[-1])
        print(f'Downloading official {filename} ({size:,} bytes)', flush=True)
        download_ranges(ROOT, filename, size, checksum, checksum, url=url, auth=False)
        print(f'Verified: {filename}', flush=True)
