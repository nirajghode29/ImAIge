"""Real GPU smoke check in an isolated workspace; no user canvases are changed."""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient
from backend.app import create_app
from backend.config import Settings
from backend.model_library import ModelLibrary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wait-minutes', type=int, default=30)
    args = parser.parse_args()
    data = ROOT / 'app_data' / 'flux-validation'
    settings = Settings(data_dir=data, output_dir=data / 'outputs')
    app = create_app(settings)
    deadline = time.monotonic() + args.wait_minutes * 60
    with TestClient(app) as client:
        while True:
            model = next(m for m in client.get('/api/models').json() if m['id'] == 'flux3')
            if model['ready'] and model['runtime_ready']:
                break
            if time.monotonic() > deadline:
                raise RuntimeError('FLUX files/runtime are not ready yet. Re-run after setup finishes.')
            print(f'Waiting for verified FLUX bundle: {len(model["missing"])} component(s) remaining', flush=True)
            time.sleep(15)

        def run(mode, prompt, source_id=None):
            response = client.post('/api/jobs', json=dict(tab_id='flux-validation', model_id='flux3',
                mode=mode, prompt=prompt, width=512, height=512, steps=16, guidance=1,
                seed=314159, source_id=source_id, preview_every=5))
            if response.status_code != 202:
                raise RuntimeError(response.text)
            job = response.json()
            previous = None
            end = time.monotonic() + 20 * 60
            while time.monotonic() < end:
                job = client.get('/api/jobs/' + job['id']).json()
                summary = job['status'], job.get('step'), job.get('message')
                if summary != previous:
                    print(mode, summary, flush=True)
                    previous = summary
                if job['status'] in ['error', 'cancelled']:
                    raise RuntimeError(job['message'])
                if job['status'] == 'complete':
                    asset = client.get('/api/assets/' + job['asset_id']).json()
                    assert asset['model_family'] == 'flux3'
                    assert asset['width'] == asset['height'] == 512
                    if not job.get('preview'):
                        raise RuntimeError('The image completed but no live FLUX preview was produced: ' + str(job.get('preview_warning')))
                    return asset
                time.sleep(2)
            client.post('/api/jobs/' + job['id'] + '/cancel')
            raise RuntimeError('FLUX validation timed out; the owned job was cancelled.')

        created = run('generate', 'A studio product photograph of a small glossy red ceramic teapot on a cream table, soft daylight, a plain mint green background, centered composition.')
        edited = run('edit', 'Change the red teapot to deep cobalt blue. Keep its shape, the table, background, lighting and composition.', created['id'])
        report = dict(generate=created, edit=edited)
        (data / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        workspace = dict(tabs=[dict(id='flux-validation', name='FLUX 3 · create & edit', mode='edit',
            models=dict(generate='flux3', edit='flux3'), prompt=edited['prompt'],
            negative_prompt='', ratio='1:1', quality='512', steps=16, guidance=1, seed=314159,
            preview=True, source=created, selected=edited['id'], region=None, job=None)], active='flux-validation')
        client.put('/api/workspace', json=workspace)
        print('REAL FLUX GPU VALIDATION COMPLETE', flush=True)
        print(json.dumps(report, indent=2), flush=True)


if __name__ == '__main__':
    main()
