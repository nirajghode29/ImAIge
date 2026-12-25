"""Manage an isolated SAM process and release it before image inference."""
import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

from .config import ROOT
from .processes import terminate_worker


class SelectorService:
    def __init__(self, settings):
        self.settings = settings
        self.process = None
        self.lock = threading.RLock()
        self.timer = None
        self.responses = None

    def ready(self):
        root = Path(self.settings.selector_path)
        return all((root / name).is_file() for name in ('config.json', 'preprocessor_config.json', 'model.safetensors'))

    def stop(self):
        with self.lock:
            if self.timer:
                self.timer.cancel(); self.timer = None
            if self.process:
                process, self.process = self.process, None
                terminate_worker(process)
                for stream in (process.stdin, process.stdout):
                    if stream:
                        stream.close()

    def _start(self):
        self.responses = queue.Queue()
        env = dict(os.environ, HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', PYTHONUNBUFFERED='1')
        with (self.settings.data_dir / 'selector.log').open('a', encoding='utf-8') as log:
            self.process = subprocess.Popen([sys.executable, '-m', 'backend.selector_worker'], cwd=ROOT,
                env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
                text=True, encoding='utf-8', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        process, responses = self.process, self.responses

        def read():
            try:
                for line in process.stdout:
                    try:
                        value = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(value, dict) and ('masks' in value or 'error' in value):
                        responses.put(value)
            finally:
                responses.put({'error': 'The object selector stopped. Try again; details are in selector.log.'})
        threading.Thread(target=read, daemon=True).start()

    def predict(self, image_path, points):
        with self.lock:
            if not self.ready():
                raise ValueError('Object selection needs its local model. Run scripts/download_selector.py, then try again.')
            if self.timer:
                self.timer.cancel(); self.timer = None
            if not self.process or self.process.poll() is not None:
                self.stop(); self._start()
            try:
                self.process.stdin.write(json.dumps({'model_path': self.settings.selector_path,
                    'image_path': str(image_path), 'points': points}) + '\n')
                self.process.stdin.flush()
                result = self.responses.get(timeout=90)
                if 'error' in result:
                    raise ValueError(result['error'])
                return result
            except (OSError, queue.Empty) as exc:
                self.stop()
                raise ValueError('Object selection timed out or stopped. You can keep refining with the manual tools.') from exc
            finally:
                if self.process:
                    self.timer = threading.Timer(25, self.stop)
                    self.timer.daemon = True
                    self.timer.start()
