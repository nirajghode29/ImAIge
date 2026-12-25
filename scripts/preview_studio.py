"""Run a separate, seeded UI-check studio with a CPU-only simulated worker.

Uses app_data/layout-preview and port 7861; never touches the live workspace.
"""
import argparse
import shutil
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import uvicorn
from PIL import Image
from backend.app import create_app
from backend.config import Settings
from backend.images import save_upload
from backend.regions import save_region

parser=argparse.ArgumentParser()
parser.add_argument('--port',type=int,default=7861)
parser.add_argument('--flux-validation',action='store_true',help='Display the real GPU validation results with the real inference worker.')
args=parser.parse_args()
data=ROOT/'app_data'/('flux-validation' if args.flux_validation else 'layout-preview')
if args.flux_validation and not (data/'report.json').is_file():
    raise SystemExit('Run scripts/validate_flux.py successfully first.')
settings=Settings(data_dir=data,output_dir=data/'outputs')
app=create_app(settings,worker_module='backend.worker' if args.flux_validation else 'tests.preview_worker')
store=app.state.store
if not args.flux_validation and not store.get('state','workspace'):
    picture=data/'outputs'/'sample.png'
    original=ROOT/'outputs'/'2026-11-03'/'121330-generate-b17c3961.png'
    if original.is_file():shutil.copyfile(original,picture)
    else:Image.new('RGB',(512,512),'#b99ade').save(picture)
    with picture.open('rb') as stream:
        source=save_upload(data/'uploads',stream,'greenhouse.png')
    store.put('assets',source)
    region=save_region(data/'regions',source,{'x':.2,'y':.2,'width':.6,'height':.6},None,8)
    store.put('assets',region)
    output={'id':'layout-sample','kind':'output','tab_id':'layout-gallery','path':str(picture),
            'width':512,'height':512,'mode':'generate','prompt':'A greenhouse above peach clouds.',
            'seed':123,'created_at':time.time()}
    store.put('assets',output)
    def tab(id,name,**extra):
        return {'id':id,'name':name,'mode':'generate','prompt':'A tiny greenhouse floating above peach clouds.',
                'negative_prompt':'','ratio':'1:1','quality':'512','steps':6,'guidance':3,'seed':-1,
                'preview':True,'source':None,'region':None,'selected':None,'job':None,**extra}
    tabs=[tab('layout-create','Create'),tab('layout-gallery','Greenhouse',selected=output['id']),
          tab('layout-edit','Local edit',mode='edit',source=source,region=region,selected=source['id'],prompt='Make the selected area warmer.'),
          tab('layout-other','Another idea')]
    store.put('state',{'id':'workspace','tabs':tabs,'active':'layout-create'})
uvicorn.run(app,host='127.0.0.1',port=args.port)
