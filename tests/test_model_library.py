import json
import struct
from pathlib import Path

from backend.model_library import FLUX_FILES, ModelLibrary, flux_readiness
from .test_studio import studio, make_model, submit, wait


def write_tensor(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    header = json.dumps({'tensor': {'dtype': 'U8', 'shape': [8], 'data_offsets': [0, 8]}}).encode()
    header += b' ' * (-len(header) % 8)
    path.write_bytes(struct.pack('<Q', len(header)) + header + bytes(8))


def test_catalog_names_logos_and_supported_modes(studio):
    client, _, _ = studio
    models = {m['id']: m for m in client.get('/api/models').json()}
    assert set(models) == {'moss', 'qwen', 'flux3'}
    assert models['flux3']['modes'] == ['generate', 'edit']
    assert models['flux3']['steps'] == 16
    assert not models['flux3']['ready']
    for model in models.values():
        assert model['name'] and model['logo']
        assert client.get(model['logo']).status_code == 200
    assert client.post('/api/jobs', json=dict(tab_id='bad-mode', mode='generate', model_id='qwen', prompt='test')).status_code == 422
    assert client.post('/api/jobs', json=dict(tab_id='unknown', model_id='unknown', prompt='test')).status_code == 422


def test_local_profiles_persist_and_queued_job_keeps_original_path(studio):
    client, app, settings = studio
    local = settings.data_dir / 'alternative-moss'
    make_model(local, 'generate')
    profile = client.post('/api/models', json=dict(family='moss', path=str(local), name='My MOSS')).json()
    assert profile['ready'] and profile['name'] == 'My MOSS'
    active = submit(client, prompt='slow')
    wait(client, active, ('running',))
    queued = submit(client, 'custom', model_id=profile['id'])
    assert queued['model_path'] == str(local.resolve())
    assert client.put('/api/models/' + profile['id'], json=dict(family='moss', path=settings.moss_path, name='Renamed MOSS')).status_code == 200
    assert client.get('/api/jobs/' + queued['id']).json()['model_path'] == str(local.resolve())
    client.post('/api/jobs/' + active['id'] + '/cancel')
    done = wait(client, queued)
    assert done['status'] == 'complete'
    asset = client.get('/api/assets/' + done['asset_id']).json()
    assert asset['model_name'] == 'My MOSS'
    assert asset['model_id'] == profile['id']
    reloaded = ModelLibrary(settings, app.state.store)
    assert reloaded.get(profile['id'])['name'] == 'Renamed MOSS'
    assert reloaded.get(profile['id'])['path'] == settings.moss_path
    for path in ['relative-folder', str(local / 'missing')]:
        assert client.post('/api/models', json=dict(family='moss', path=path)).status_code == 422


def test_flux_complete_files_both_modes_and_output_provenance(studio, monkeypatch):
    client, app, settings = studio
    root = Path(settings.flux_path)
    for name in FLUX_FILES:
        write_tensor(root / name)
    assert flux_readiness(str(root))['ready']
    monkeypatch.setattr(ModelLibrary, 'runtime', lambda self, family: dict(ready=True, missing=[]))
    created = wait(client, submit(client, model_id='flux3', steps=16))
    assert created['status'] == 'complete'
    edited = wait(client, submit(client, 'flux-edit', mode='edit', model_id='flux3', source_id=created['asset_id'], steps=16))
    assert edited['status'] == 'complete'
    asset = client.get('/api/assets/' + edited['asset_id']).json()
    assert asset['model_family'] == 'flux3'
    assert asset['model_name'] == 'FLUX 3 Image Klein'
    assert asset['source_id'] == created['asset_id']
    assert client.get('/api/jobs/' + edited['id']).json()['guidance'] == 1
    # Truncating an otherwise valid tensor makes the same profile unavailable.
    first = root / FLUX_FILES[0]
    first.write_bytes(first.read_bytes()[:-1])
    assert not flux_readiness(str(root))['ready']
    assert client.post('/api/jobs', json=dict(tab_id='truncated', model_id='flux3', prompt='test')).status_code == 409


def test_flux_runtime_missing_blocks_submission(studio, monkeypatch):
    client, _, settings = studio
    for name in FLUX_FILES:
        write_tensor(Path(settings.flux_path) / name)
    monkeypatch.setattr(ModelLibrary, 'runtime', lambda self, family: dict(ready=False, missing=['runtime']))
    response = client.post('/api/jobs', json=dict(tab_id='no-runtime', model_id='flux3', prompt='test'))
    assert response.status_code == 409
    assert 'runtime' in response.json()['detail']


def test_folder_browser_reads_only_directories_and_handles_missing_paths(studio):
    client, _, settings = studio
    root = settings.data_dir
    (root / 'A local model').mkdir()
    (root / '.hidden').mkdir()
    (root / 'not-a-folder.txt').write_text('test')
    response = client.get('/api/model-folders', params={'path': str(root)})
    assert response.status_code == 200
    names = [p['name'] for p in response.json()['folders']]
    assert 'A local model' in names
    assert '.hidden' not in names and 'not-a-folder.txt' not in names
    assert response.json()['parent'] == str(root.parent)
    assert client.get('/api/model-folders', params={'path': 'relative'}).status_code == 422
    assert client.get('/api/model-folders', params={'path': str(root / 'missing')}).status_code == 422


def test_delayed_workspace_save_cannot_overwrite_selected_model(studio):
    client, _, _ = studio
    latest = dict(tabs=[dict(id='canvas', models=dict(generate='flux3', edit='qwen'))], updated_at=200)
    older = dict(tabs=[dict(id='canvas', models=dict(generate='moss', edit='qwen'))], updated_at=100)
    assert client.put('/api/workspace', json=latest).status_code == 200
    assert client.put('/api/workspace', json=older).json()['stale']
    assert client.get('/api/workspace').json()['tabs'][0]['models']['generate'] == 'flux3'


def test_legacy_int8_upsampler_and_corrupt_tensor_header(tmp_path):
    for name in FLUX_FILES:
        if 'prompt_upsampler' not in name:
            write_tensor(tmp_path / name)
    write_tensor(tmp_path / 'text_encoders/qwen3.5_9b_flux3_prompt_upsampler_int8_convrot.safetensors')
    assert flux_readiness(str(tmp_path))['ready']
    (tmp_path / FLUX_FILES[0]).write_bytes(struct.pack('<Q', 2) + b'[]')
    assert not flux_readiness(str(tmp_path))['ready']
