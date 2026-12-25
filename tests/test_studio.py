import io
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.app import create_app
from backend.config import Settings, model_readiness
from backend.images import MAX_UPLOAD_BYTES, REFERENCE_MAX_PIXELS, REFERENCE_MAX_EDGE


def make_model(root, mode):
    for component in ['transformer', 'text_encoder', 'vae']:
        (root / component).mkdir(parents=True)
        (root / component / 'config.json').write_text('{}')
        (root / component / 'model.safetensors').write_bytes(b'x' * 2048)
    for name in ['model_index.json', 'scheduler/scheduler_config.json', 'tokenizer/tokenizer_config.json',
                 'pipeline_moss_image.py' if mode == 'generate' else 'processor/preprocessor_config.json']:
        path = root / name
        path.parent.mkdir(exist_ok=True)
        path.write_text('{}')


@pytest.fixture
def studio(tmp_path):
    moss, qwen = tmp_path / 'moss', tmp_path / 'qwen'
    make_model(moss, 'generate'); make_model(qwen, 'edit')
    settings = Settings(moss_path=str(moss), qwen_path=str(qwen),
                        flux_path=str(tmp_path / 'flux'),
                        data_dir=tmp_path / 'data', output_dir=tmp_path / 'output')
    app = create_app(settings, worker_module='tests.fake_worker')
    with TestClient(app) as client:
        yield client, app, settings


def submit(client, tab='first', **kwargs):
    response = client.post('/api/jobs', json={'tab_id': tab, 'prompt': 'a glass garden', **kwargs})
    assert response.status_code == 202, response.text
    return response.json()


def wait(client, job, statuses=('complete', 'error', 'cancelled')):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        state = client.get(f'/api/jobs/{job["id"]}').json()
        if state['status'] in statuses:
            return state
        time.sleep(.03)
    pytest.fail('Job did not reach expected state')


def test_queue_serializes_models_and_saves_lineage(studio):
    client, app, settings = studio
    first = submit(client)
    second = submit(client, 'second')
    done = wait(client, first)
    assert done['status'] == 'complete'
    assert wait(client, second)['status'] == 'complete'
    edit = submit(client, 'editor', mode='edit', source_id=done['asset_id'])
    edited = wait(client, edit)
    assert edited['status'] == 'complete'
    asset = client.get('/api/assets/' + edited['asset_id']).json()
    assert asset['source_id'] == done['asset_id']
    assert asset['mode'] == 'edit'
    lifecycle = [json.loads(line) for line in (settings.output_dir / 'lifecycle.jsonl').read_text().splitlines()]
    assert [e['phase'] for e in lifecycle] == ['start', 'end'] * 3
    assert len({e['pid'] for e in lifecycle}) == 3
    assert all(lifecycle[i]['time'] <= lifecycle[i + 1]['time'] for i in range(len(lifecycle) - 1))
    response = client.get(f'/api/assets/{asset["id"]}/image?download=true')
    assert response.headers['content-disposition'].startswith('attachment')
    assert Image.open(io.BytesIO(response.content)).size == (64, 64)
    assert len(client.get('/api/assets?tab_id=editor').json()) == 1
    events = client.get(f'/api/jobs/{edit["id"]}/events').text
    assert '"status": "complete"' in events


def test_successive_edits_use_each_version_and_can_branch_from_a_previous_one(studio):
    client, _, _ = studio
    generated = wait(client, submit(client, 'same-photo'))
    first = wait(client, submit(client, 'same-photo', mode='edit', source_id=generated['asset_id']))
    second = wait(client, submit(client, 'same-photo', mode='edit', source_id=first['asset_id']))
    branch = wait(client, submit(client, 'same-photo', mode='edit', source_id=generated['asset_id']))
    versions = client.get('/api/assets?tab_id=same-photo').json()
    by_id = {a['id']: a for a in versions}
    assert len(versions) == 4
    assert by_id[second['asset_id']]['source_id'] == first['asset_id']
    assert by_id[first['asset_id']]['source_id'] == generated['asset_id']
    assert by_id[branch['asset_id']]['source_id'] == generated['asset_id']
    assert client.get(f'/api/assets/{second["asset_id"]}/image?download=true').status_code == 200
    workspace = {'tabs': [{'id': 'same-photo', 'mode': 'edit', 'selected': generated['asset_id'],
                          'source': by_id[generated['asset_id']],
                          'discarded_versions': [first['asset_id']], 'redo_versions': []}],
                 'active': 'same-photo'}
    assert client.put('/api/workspace', json=workspace).status_code == 200
    saved = client.get('/api/workspace').json()['tabs'][0]
    assert saved['selected'] == generated['asset_id']
    assert saved['discarded_versions'] == [first['asset_id']]
    assert len(client.get('/api/assets?tab_id=same-photo').json()) == 4


def test_cancel_active_and_queued_jobs_and_recover(studio):
    client, app, settings = studio
    active = submit(client, prompt='slow')
    wait(client, active, ('running',))
    queued = submit(client, 'queued')
    client.post(f'/api/jobs/{queued["id"]}/cancel')
    client.post(f'/api/jobs/{active["id"]}/cancel')
    assert wait(client, active)['status'] == 'cancelled'
    assert wait(client, queued)['status'] == 'cancelled'
    next_job = submit(client, 'after-cancel')
    assert wait(client, next_job)['status'] == 'complete'
    started = [json.loads(line)['job'] for line in (settings.output_dir / 'lifecycle.jsonl').read_text().splitlines()
               if json.loads(line)['phase'] == 'start']
    assert queued['id'] not in started
    assert client.get('/api/assets?tab_id=first').json() == []


def test_failed_model_does_not_stall_queue(studio):
    client, _, _ = studio
    failed = submit(client, prompt='fail')
    next_job = submit(client, 'next')
    assert wait(client, failed)['message'] == 'Test inference failure'
    assert wait(client, next_job)['status'] == 'complete'


def test_upload_workspace_and_request_validation(studio):
    client, _, _ = studio
    png = io.BytesIO(); Image.new('RGB', (83, 71)).save(png, format='PNG')
    upload = client.post('/api/upload', files={'file': ('test.png', png.getvalue(), 'image/png')})
    assert upload.status_code == 201
    assert upload.json()['width'] == 83
    assert client.get(f'/api/assets/{upload.json()["id"]}/image').status_code == 200
    assert client.post('/api/upload', files={'file': ('bad.png', b'not an image', 'image/png')}).status_code == 422
    for body in [{'width': 513}, {'prompt': '  '}, {'steps': 0}, {'mode': 'edit'}, {'seed': -2}]:
        assert client.post('/api/jobs', json={'tab_id': 'validation', 'prompt': 'garden', **body}).status_code == 422
    assert client.post('/api/jobs', json={'tab_id': 'x', 'prompt': 'garden'}, headers={'Origin': 'https://other-site.example'}).status_code == 403
    assert client.get('/api/status', headers={'Host': 'attacker.example'}).status_code == 403
    assert client.put('/api/workspace', json={'tabs': [{'id': 'saved'}], 'active': 'saved'}).status_code == 200
    assert client.get('/api/workspace').json()['tabs'][0]['id'] == 'saved'
    assert client.get('/').status_code == 200
    assert client.get('/app.js').status_code == 200


def test_missing_shards_block_jobs_until_download_finishes(studio):
    client, _, settings = studio
    root = Path(settings.qwen_path)
    index = root / 'transformer' / 'model.safetensors.index.json'
    index.write_text(json.dumps({'weight_map': {'a': 'part-1.safetensors', 'b': 'part-2.safetensors'}}))
    assert not model_readiness(str(root), 'edit')['ready']
    assert client.post('/api/jobs', json={'tab_id': 'blocked', 'prompt': 'edit', 'mode': 'edit'}).status_code == 409
    for shard in ['part-1.safetensors', 'part-2.safetensors']:
        (root / 'transformer' / shard).write_bytes(b'w' * 2048)
    assert client.get('/api/status').json()['models']['edit']['ready']


def test_duplicate_tab_job_rejected(studio):
    client, _, _ = studio
    job = submit(client, prompt='slow')
    assert client.post('/api/jobs', json={'tab_id': 'first', 'prompt': 'duplicate'}).status_code == 409
    client.post(f'/api/jobs/{job["id"]}/cancel')


def test_large_photo_keeps_full_original_and_uses_small_edit_reference(studio):
    client, _, _ = studio
    photo = io.BytesIO()
    with Image.new('RGB', (7418, 5564), '#9276bf') as image:
        image.save(photo, format='JPEG', quality=90)
    original = photo.getvalue()
    response = client.post('/api/upload', files={'file': ('large-photo.jpg', original, 'image/jpeg')})
    assert response.status_code == 201, response.text
    asset = response.json()
    assert (asset['width'], asset['height']) == (7418, 5564)
    assert asset['working_width'] * asset['working_height'] <= REFERENCE_MAX_PIXELS
    assert max(asset['working_width'], asset['working_height']) <= REFERENCE_MAX_EDGE
    assert abs(asset['working_width'] / asset['working_height'] - 7418 / 5564) < .003
    preview = client.get(f'/api/assets/{asset["id"]}/image')
    assert Image.open(io.BytesIO(preview.content)).size == (asset['working_width'], asset['working_height'])
    download = client.get(f'/api/assets/{asset["id"]}/image?download=true')
    assert download.headers['content-type'] == 'image/jpeg'
    assert download.content == original
    job = submit(client, 'large-photo', mode='edit', source_id=asset['id'], width=768, height=576)
    assert job['source_path'] == asset['working_path']
    assert wait(client, job)['status'] == 'complete'


def test_reference_rotation_and_upload_size_cleanup(studio, monkeypatch):
    client, _, settings = studio
    photo = io.BytesIO()
    with Image.new('RGB', (120, 80), '#658ab0') as image:
        exif = Image.Exif(); exif[274] = 6
        image.save(photo, format='JPEG', exif=exif)
    response = client.post('/api/upload', files={'file': ('rotated.jpg', photo.getvalue(), 'image/jpeg')})
    assert response.status_code == 201
    asset = response.json()
    assert (asset['width'], asset['height']) == (80, 120)
    assert Image.open(asset['working_path']).size == (80, 120)
    assert client.get('/api/status').json()['upload_limits']['bytes'] == MAX_UPLOAD_BYTES
    before = set((settings.data_dir / 'uploads').iterdir())
    monkeypatch.setattr('backend.images.MAX_UPLOAD_BYTES', 10)
    response = client.post('/api/upload', files={'file': ('too-big.jpg', photo.getvalue(), 'image/jpeg')})
    assert response.status_code == 413
    assert '256 MB' in response.json()['detail']
    assert set((settings.data_dir / 'uploads').iterdir()) == before


def test_pixel_limit_reports_the_actual_limit_and_cleans_up(studio, monkeypatch):
    client, _, settings = studio
    photo = io.BytesIO()
    Image.new('RGB', (20, 20)).save(photo, format='PNG')
    monkeypatch.setattr('backend.images.MAX_IMAGE_PIXELS', 300)
    response = client.post('/api/upload', files={'file': ('too-many-pixels.png', photo.getvalue(), 'image/png')})
    assert response.status_code == 422
    assert '100-megapixel' in response.json()['detail']
    assert list((settings.data_dir / 'uploads').iterdir()) == []


def test_valid_image_larger_than_previous_32_mb_limit(studio):
    client, _, _ = studio
    photo = io.BytesIO()
    with Image.new('RGB', (3500, 3500), '#c49ace') as image:
        image.save(photo, format='PNG', compress_level=0)
    original = photo.getvalue()
    assert len(original) > 32 * 1024 * 1024
    response = client.post('/api/upload', files={'file': ('large-file.png', original, 'image/png')})
    assert response.status_code == 201, response.text
    asset = response.json()
    assert (asset['width'], asset['height']) == (3500, 3500)
    assert Path(asset['path']).read_bytes() == original
    assert asset['working_width'] * asset['working_height'] <= REFERENCE_MAX_PIXELS
