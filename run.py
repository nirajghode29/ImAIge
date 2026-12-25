import argparse
import threading
import webbrowser
import json
import sys
from urllib.error import URLError
from urllib.request import urlopen

import uvicorn

from backend.app import create_app

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='ImAIge local image studio')
    parser.add_argument('--port', type=int, default=7860)
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    url = f'http://127.0.0.1:{args.port}'
    try:
        with urlopen(url + '/api/status', timeout=1) as response:
            existing = json.load(response)
        if existing.get('app') == 'imaige-studio':
            print(f'ImAIge Studio is already running at {url}')
            if not args.no_browser:
                webbrowser.open(url)
            sys.exit(0)
    except (URLError, OSError, ValueError):
        pass
    if not args.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run(create_app(), host='127.0.0.1', port=args.port)
