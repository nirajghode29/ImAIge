from pathlib import Path
import base64
import io
import json
import time

from PIL import Image

from tests.test_studio import studio,submit,wait
from tests.test_regions import upload


def test_object_selection_receives_native_crop_and_include_exclude_points(studio,monkeypatch):
    client,app,_=studio
    source=upload(client,size=(2400,1800))
    received=[]
    def predict(path,points):
        received.append((path,points))
        with Image.open(path) as reference:
            assert reference.size==(600,450)
        return {'masks':[{'mask':'data:image/png;base64,test','score':.9}],'width':600,'height':450}
    monkeypatch.setattr(app.state.selector,'predict',predict)
    body={'source_id':source['id'],'crop':{'x':.25,'y':.25,'width':.25,'height':.25},
          'points':[{'x':.4,'y':.4,'label':1},{'x':.6,'y':.3,'label':0}]}
    assert client.post('/api/select-object',json=body).status_code==200
    assert received[0][1]==body['points']
    assert client.post('/api/select-object',json=body).status_code==200
    assert received[0][0]==received[1][0]
    assert client.post('/api/select-object',json={**body,'points':[{'x':.5,'y':.5,'label':0}]}).status_code==422
    assert client.post('/api/select-object',json={**body,'points':[{'x':2,'y':.5,'label':1}]}).status_code==422
    assert client.post('/api/select-object',json={**body,'crop':{'x':.9,'y':0,'width':.5,'height':1}}).status_code==422


def test_selector_does_not_load_alongside_image_inference(studio,monkeypatch):
    client,app,_=studio
    source=upload(client)
    calls=[]
    app.state.manager.before_inference=lambda:calls.append('released-selector')
    job=submit(client,prompt='slow')
    wait(client,job,('running',))
    def forbidden(*args):
        raise AssertionError('Selector must not run during image inference')
    monkeypatch.setattr(app.state.selector,'predict',forbidden)
    response=client.post('/api/select-object',json={'source_id':source['id'],'crop':{'x':0,'y':0,'width':1,'height':1},'points':[{'x':.5,'y':.5,'label':1}]})
    assert response.status_code==409
    assert calls==['released-selector']
    client.post(f'/api/jobs/{job["id"]}/cancel')
    assert client.post('/api/select-object/release').status_code==200


def test_cancel_stops_actual_python_child_before_next_job(studio):
    client,_,settings=studio
    job=submit(client,prompt='slow')
    wait(client,job,('running',))
    start=time.monotonic()
    client.post(f'/api/jobs/{job["id"]}/cancel')
    next_job=submit(client,'after-kill')
    assert wait(client,next_job)['status']=='complete'
    assert time.monotonic()-start<1.8
    events=[json.loads(line) for line in (settings.output_dir/'lifecycle.jsonl').read_text().splitlines()]
    assert not any(e['job']==job['id'] and e['phase']=='end' for e in events)
