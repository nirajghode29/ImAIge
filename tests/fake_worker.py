"""Small deterministic process used only by queue / API integration tests."""
import json
import os
import sys
import time
from pathlib import Path

from PIL import Image

job = json.loads(sys.stdin.readline())
folder = Path(job['output_dir'])
with (folder / 'lifecycle.jsonl').open('a') as log:
    log.write(json.dumps({'phase': 'start', 'job': job['id'], 'time': time.time(), 'pid': os.getpid()}) + '\n')
print(json.dumps({'event': 'progress', 'status': 'running', 'step': 1, 'progress': 50}), flush=True)
time.sleep(2 if job['prompt'] == 'slow' else .15)
if job['prompt'] == 'fail':
    print(json.dumps({'event': 'error', 'message': 'Test inference failure'}), flush=True)
    sys.exit(1)
path = folder / f'{job["id"]}.png'
result = Image.new('RGB', (64, 64), '#b99ade')
if job.get('region'):
    from backend.regions import composite_region
    result = composite_region(result, job['region'])
from backend.output import save_result
saved = save_result(result, job, .2)
with (folder / 'lifecycle.jsonl').open('a') as log:
    log.write(json.dumps({'phase': 'end', 'job': job['id'], 'time': time.time(), 'pid': os.getpid()}) + '\n')
print(json.dumps({'event': 'result', **saved}), flush=True)
