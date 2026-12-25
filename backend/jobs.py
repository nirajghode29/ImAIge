from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from .config import ROOT
from .processes import terminate_worker

TERMINAL = {'complete', 'error', 'cancelled'}


class JobManager:
    """One FIFO consumer and one inference process across ALL tabs and clients.

    A child is reaped before the next one starts, so CUDA context destruction
    releases every model and allocation even after cancellation or an OOM.
    """
    def __init__(self, settings, store, worker_module='backend.worker'):
        self.settings, self.store, self.worker_module = settings, store, worker_module
        self.pending = queue.Queue()
        self.lock = threading.RLock()
        self.events = {}
        self.active = None
        self.process = None
        self.stopping = False
        self.before_inference = None
        self.thread = threading.Thread(target=self._consume, daemon=True)
        self.thread.start()

    def emit(self, job_id, **event):
        with self.lock:
            job = self.store.get('jobs', job_id)
            job.update(event)
            job['updated_at'] = time.time()
            self.store.put('jobs', job)
            history = self.events.setdefault(job_id, [])
            history.append({'seq': len(history) + 1, **event})

    def submit(self, request):
        with self.lock:
            for job in self.store.all('jobs'):
                if job['tab_id'] == request['tab_id'] and job['status'] not in TERMINAL:
                    raise ValueError('This tab already has an image in progress.')
            if sum(j['status'] not in TERMINAL for j in self.store.all('jobs')) >= 20:
                raise ValueError('The queue is full. Wait for an image to finish.')
            job = {**request, 'id': uuid.uuid4().hex, 'status': 'queued',
                   'progress': 0, 'message': 'Waiting for the GPU', 'created_at': time.time()}
            self.store.put('jobs', job)
            self.events[job['id']] = []
            self.emit(job['id'], status='queued', message='Waiting for the GPU')
            self.pending.put(job['id'])
            return self.store.get('jobs', job['id'])

    def cancel(self, job_id):
        with self.lock:
            job = self.store.get('jobs', job_id)
            if not job or job['status'] in TERMINAL:
                return
            self.emit(job_id, status='cancelled', message='Cancelled', progress=0)
            if self.active == job_id and self.process and self.process.poll() is None:
                terminate_worker(self.process)

    def _consume(self):
        while True:
            job_id = self.pending.get()
            if job_id is None:
                return
            try:
                with self.lock:
                    job = self.store.get('jobs', job_id)
                    if self.stopping or job['status'] == 'cancelled':
                        continue
                    if self.before_inference:
                        self.before_inference()
                    self.active = job_id
                    self.emit(job_id, status='loading', message='Preparing the model', progress=0)
                    env = os.environ.copy()
                    env.update(PYTHONUNBUFFERED='1', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
                               HF_HOME=str(self.settings.data_dir / 'hf_cache'))
                    with open(self.settings.data_dir / 'worker.log', 'a', encoding='utf-8') as log:
                        worker_python = sys.executable
                        worker_module = self.worker_module
                        if job.get('model_family') == 'flux3' and self.worker_module == 'backend.worker':
                            worker_python = str(ROOT / 'app_data' / 'runtimes' / 'flux-env' / 'Scripts' / 'python.exe')
                            worker_module = 'backend.flux_worker'
                        self.process = subprocess.Popen(
                            [worker_python, '-m', worker_module], cwd=ROOT, env=env,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
                            text=True, encoding='utf-8', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                    process = self.process
                    process.stdin.write(json.dumps({**job, 'moss_path': self.settings.moss_path,
                        'qwen_path': self.settings.qwen_path,
                        'output_dir': str(self.settings.output_dir),
                        'preview_dir': str(self.settings.data_dir / 'previews')}) + '\n')
                    process.stdin.close()
                result = None
                for line in process.stdout:
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(event, dict) or 'event' not in event:
                        continue
                    with self.lock:
                        if self.store.get('jobs', job_id)['status'] == 'cancelled':
                            continue
                        kind = event.pop('event')
                        if kind == 'result':
                            result = event
                        elif kind == 'error':
                            self.emit(job_id, status='error', message=event['message'])
                        else:
                            self.emit(job_id, **event)
                # Reap the process BEFORE recording completion or taking another job.
                code = process.wait()
                with self.lock:
                    current = self.store.get('jobs', job_id)
                    if current['status'] not in TERMINAL:
                        if result and code == 0:
                            asset = {**result, 'id': uuid.uuid4().hex, 'tab_id': job['tab_id'],
                                     'prompt': job['prompt'], 'mode': job['mode'], 'seed': job['seed'],
                                     'steps': job['steps'], 'guidance': job['guidance'],
                                     'model_id': job.get('model_id'), 'model_family': job.get('model_family'),
                                     'model_name': job.get('model_name'), 'model_logo': job.get('model_logo'),
                                     'source_id': job.get('source_id'), 'created_at': time.time(), 'kind': 'output'}
                            self.store.put('assets', asset)
                            self.emit(job_id, status='complete', message='Your image is ready',
                                      progress=100, asset_id=asset['id'])
                        else:
                            self.emit(job_id, status='error', message=f'The model process stopped (code {code}). See app_data/worker.log.')
            except Exception as exc:
                with self.lock:
                    if self.store.get('jobs', job_id)['status'] not in TERMINAL:
                        self.emit(job_id, status='error', message=str(exc))
            finally:
                process = self.process
                if process is not None:
                    if process.poll() is None:
                        terminate_worker(process)
                    process.wait()
                    if process.stdout:
                        process.stdout.close()
                with self.lock:
                    self.process = None
                    self.active = None
                self.pending.task_done()

    def shutdown(self):
        with self.lock:
            self.stopping = True
            for job in self.store.all('jobs'):
                if job['status'] not in TERMINAL:
                    self.cancel(job['id'])
            self.pending.put(None)
        self.thread.join(timeout=30)
