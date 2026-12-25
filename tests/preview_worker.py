"""Slow, CPU-only preview fixture for exercising the actual studio UI/SSE flow."""
import json
import sys
import time
from pathlib import Path

from PIL import Image, ImageFilter
from backend.config import ROOT
from backend.output import save_result

job=json.loads(sys.stdin.readline())
def emit(**data):
    print(json.dumps(data),flush=True)
sample=ROOT/'outputs'/'2026-11-03'/'121330-generate-b17c3961.png'
image=Image.open(sample).convert('RGB') if sample.is_file() else Image.new('RGB',(512,512),'#b99ade')
emit(event='progress',status='loading',progress=3,message='Preparing the model')
time.sleep(1)
emit(event='progress',status='encoding',progress=8,message='Encoding your prompt')
time.sleep(1)
for step,radius in [(1,12),(3,4),(6,0)]:
    data=dict(event='progress',status='running',step=step,total=6,progress=10+step*14,message=f'Refining image · step {step} / 6')
    if job.get('preview_every'):
        name=f'{job["id"]}-{step}.jpg'
        with image.filter(ImageFilter.GaussianBlur(radius)) as preview:
            preview.save(Path(job['preview_dir'])/name,quality=90)
        data['preview']=name
    emit(**data)
    time.sleep(3 if job.get('preview_every') else .1)
if job.get('region'):
    from backend.regions import composite_region
    image=composite_region(image,job['region'])
saved=save_result(image,job,11)
emit(event='result',**saved)
