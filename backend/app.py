from __future__ import annotations

import asyncio
import importlib.metadata
import json
import os
import secrets
import hashlib
import time
import string
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, Field, field_validator

from .config import ROOT, Settings, model_readiness
from .jobs import JobManager, TERMINAL
from .store import Store
from .images import MAX_UPLOAD_BYTES, MAX_IMAGE_PIXELS, UploadTooLarge, save_upload
from .regions import crop_reference, save_region
from .selector import SelectorService
from .model_library import ModelLibrary


class Crop(BaseModel):
    x: float = Field(ge=0, le=1, allow_inf_nan=False)
    y: float = Field(ge=0, le=1, allow_inf_nan=False)
    width: float = Field(gt=0, le=1, allow_inf_nan=False)
    height: float = Field(gt=0, le=1, allow_inf_nan=False)


class RegionRequest(BaseModel):
    source_id: str
    crop: Crop
    mask: str | None = Field(default=None, max_length=4_000_000)
    feather: int = Field(default=16, ge=0, le=64)


class SelectionPoint(BaseModel):
    x: float = Field(ge=0, le=1, allow_inf_nan=False)
    y: float = Field(ge=0, le=1, allow_inf_nan=False)
    label: Literal[0, 1] = 1


class SelectionRequest(BaseModel):
    source_id: str
    crop: Crop
    points: list[SelectionPoint] = Field(min_length=1, max_length=40)


class GenerationRequest(BaseModel):
    tab_id: str = Field(min_length=1, max_length=80, pattern=r'^[a-zA-Z0-9_-]+$')
    mode: Literal['generate', 'edit'] = 'generate'
    model_id: str | None = Field(default=None, max_length=80, pattern=r'^[a-zA-Z0-9_-]+$')
    prompt: str = Field(min_length=1, max_length=12000)
    negative_prompt: str = Field(default='', max_length=4000)
    width: int = Field(default=768, ge=256, le=1536)
    height: int = Field(default=768, ge=256, le=1536)
    steps: int = Field(default=30, ge=1, le=100)
    guidance: float = Field(default=3, ge=1, le=10, allow_inf_nan=False)
    seed: int = Field(default=-1, ge=-1, le=2**32 - 1)
    source_id: str | None = None
    region_id: str | None = None
    preview_every: Literal[0, 5, 10] = 5

    @field_validator('prompt')
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError('Describe the image you want to create.')
        return value.strip()

    @field_validator('width', 'height')
    @classmethod
    def dimensions(cls, value):
        if value % 16:
            raise ValueError('Canvas dimensions must be multiples of 16.')
        return value


class ModelProfileRequest(BaseModel):
    family: Literal['moss', 'qwen', 'flux3']
    path: str = Field(min_length=1, max_length=2000)
    name: str = Field(default='', max_length=80)


def create_app(settings=None, worker_module='backend.worker'):
    settings = settings or Settings()
    settings.prepare()
    (settings.data_dir / 'regions').mkdir(exist_ok=True)
    store = Store(settings.data_dir / 'studio.sqlite3')
    library = ModelLibrary(settings, store)
    manager = JobManager(settings, store, worker_module)
    selector = SelectorService(settings)
    manager.before_inference = selector.stop

    @asynccontextmanager
    async def lifespan(app):
        yield
        manager.shutdown()
        selector.stop()
        store.close()

    app = FastAPI(title='ImAIge Studio', lifespan=lifespan)
    app.state.manager, app.state.store = manager, store
    app.state.selector = selector

    @app.middleware('http')
    async def local_only(request: Request, call_next):
        # Browsers on other sites must not be able to start GPU jobs or open folders.
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            origin = request.headers.get('origin')
            if origin and origin != str(request.base_url).rstrip('/'):
                from fastapi.responses import JSONResponse
                return JSONResponse({'detail': 'Requests must come from this local app.'}, status_code=403)
        if request.url.hostname not in ('localhost', '127.0.0.1', 'testserver', '::1'):
            from fastapi.responses import JSONResponse
            return JSONResponse({'detail': 'This app is available on localhost only.'}, status_code=403)
        return await call_next(request)

    def asset_or_404(asset_id):
        asset = store.get('assets', asset_id)
        if not asset or not Path(asset['path']).is_file():
            raise HTTPException(404, 'Image not found on disk.')
        return asset

    @app.get('/api/status')
    def status():
        packages = {}
        for name in ['torch', 'diffusers', 'transformers', 'bitsandbytes']:
            try:
                packages[name] = importlib.metadata.version(name)
            except importlib.metadata.PackageNotFoundError:
                packages[name] = None
        return {'app': 'imaige-studio', 'models': {'generate': library.get('moss'),
                           'edit': library.get('qwen')}, 'model_library': library.list(),
                'active_job': manager.active, 'packages': packages, 'runtime_ready': all(packages.values()),
                'output_dir': str(settings.output_dir), 'single_model': True,
                'upload_limits': {'bytes': MAX_UPLOAD_BYTES, 'pixels': MAX_IMAGE_PIXELS},
                'selector': {'ready': selector.ready(), 'model': 'SAM 2.1 Tiny', 'device': 'cpu'},
                'queue': [j for j in store.all('jobs') if j['status'] not in TERMINAL]}

    @app.get('/api/models')
    def models():
        return library.list()

    @app.post('/api/models', status_code=201)
    def add_model(body: ModelProfileRequest):
        try:
            return library.save(**body.model_dump())
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.put('/api/models/{model_id}')
    def update_model(model_id: str, body: ModelProfileRequest):
        try:
            return library.save(**body.model_dump(), model_id=model_id)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get('/api/model-folders')
    def model_folders(path: str | None = None):
        drives = [f'{letter}:\\' for letter in string.ascii_uppercase if Path(f'{letter}:\\').is_dir()] if os.name == 'nt' else ['/']
        root = Path(path) if path else Path(settings.moss_path).parent
        if not root.is_absolute():
            raise HTTPException(422, 'Use a full folder path.')
        try:
            root = root.resolve(strict=True)
            if not root.is_dir():
                raise HTTPException(422, 'Choose a folder, rather than a file.')
            children = []
            for child in root.iterdir():
                try:
                    if child.is_dir() and not child.name.startswith('.'):
                        children.append(dict(name=child.name, path=str(child)))
                except OSError:
                    continue
            return dict(path=str(root), parent=str(root.parent) if root.parent != root else None,
                        drives=drives, folders=sorted(children, key=lambda p: p['name'].casefold()))
        except (OSError, ValueError) as exc:
            raise HTTPException(422, 'This folder is unavailable or cannot be read. Choose another folder.') from exc

    @app.post('/api/jobs', status_code=202)
    def submit(body: GenerationRequest):
        request = body.model_dump()
        try:
            readiness = library.get(body.model_id or ('moss' if body.mode == 'generate' else 'qwen'), body.mode)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if not readiness['ready']:
            raise HTTPException(409, 'Model download is incomplete. Missing: ' + ', '.join(readiness['missing']))
        if not readiness['runtime_ready']:
            raise HTTPException(409, 'This model runtime is not installed. See Models for setup status.')
        request.update(model_id=readiness['id'], model_family=readiness['family'],
                       model_name=readiness['name'], model_logo=readiness['logo'], model_path=readiness['path'])
        if readiness['family'] == 'flux3':
            request.update(guidance=1, negative_prompt='')
        if body.mode == 'edit':
            if not body.source_id:
                raise HTTPException(422, 'Choose an image to edit first.')
            source = asset_or_404(body.source_id)
            if source.get('kind') == 'edit_region':
                raise HTTPException(422, 'Choose an original image as the edit source.')
            if body.region_id:
                region = asset_or_404(body.region_id)
                if region.get('kind') != 'edit_region' or region.get('source_id') != body.source_id:
                    raise HTTPException(422, 'This region belongs to a different image. Select it again.')
                if not Path(region['mask_path']).is_file():
                    raise HTTPException(404, 'The saved mask is missing. Select the region again.')
                request['region'] = region
                request['source_path'] = region['path']
            else:
                request['source_path'] = source.get('working_path', source['path'])
            if not Path(request['source_path']).is_file():
                raise HTTPException(404, 'Reference copy not found. Please upload the image again.')
        elif body.region_id:
            raise HTTPException(422, 'Local regions are available in Edit image mode.')
        if body.seed == -1:
            request['seed'] = secrets.randbelow(2**32)
        try:
            return manager.submit(request)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.get('/api/jobs/{job_id}')
    def get_job(job_id: str):
        job = store.get('jobs', job_id)
        if not job:
            raise HTTPException(404, 'Job not found.')
        return job

    @app.post('/api/jobs/{job_id}/cancel')
    def cancel(job_id: str):
        if not store.get('jobs', job_id):
            raise HTTPException(404, 'Job not found.')
        manager.cancel(job_id)
        return {'ok': True}

    @app.get('/api/jobs/{job_id}/events')
    async def events(job_id: str, request: Request):
        if not store.get('jobs', job_id):
            raise HTTPException(404, 'Job not found.')

        async def stream():
            try:
                cursor = int(request.headers.get('last-event-id', '0'))
            except ValueError:
                cursor = 0
            # Always send a complete snapshot so reconnects survive missed events.
            yield f'data: {json.dumps(store.get("jobs", job_id))}\n\n'
            heartbeat = time.monotonic()
            while not await request.is_disconnected():
                with manager.lock:
                    pending = [e.copy() for e in manager.events.get(job_id, []) if e['seq'] > cursor]
                for event in pending:
                    cursor = event['seq']
                    yield f'id: {cursor}\ndata: {json.dumps(event)}\n\n'
                if store.get('jobs', job_id)['status'] in TERMINAL:
                    break
                if time.monotonic() - heartbeat > 10:
                    yield ': heartbeat\n\n'
                    heartbeat = time.monotonic()
                await asyncio.sleep(.25)
        return StreamingResponse(stream(), media_type='text/event-stream',
            headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})

    @app.get('/api/assets')
    def assets(tab_id: str | None = None):
        return [a for a in store.all('assets') if a.get('kind') == 'output' and
                (tab_id is None or a['tab_id'] == tab_id)]

    @app.get('/api/assets/{asset_id}')
    def asset_metadata(asset_id: str):
        return asset_or_404(asset_id)

    @app.get('/api/assets/{asset_id}/image')
    def image(asset_id: str, download: bool = False):
        asset = asset_or_404(asset_id)
        path = asset['path'] if download else asset.get('working_path', asset['path'])
        media_type = asset.get('media_type', 'image/png') if download else 'image/png'
        return FileResponse(path, media_type=media_type,
            filename=Path(asset['path']).name if download else None,
            content_disposition_type='attachment' if download else 'inline')

    @app.get('/api/assets/{asset_id}/crop-preview')
    def region_preview(asset_id: str, x: float, y: float, width: float, height: float):
        import io
        try:
            reference, _ = crop_reference(asset_or_404(asset_id),
                {'x': x, 'y': y, 'width': width, 'height': height})
            with reference:
                buffer = io.BytesIO()
                reference.save(buffer, format='PNG')
            return Response(buffer.getvalue(), media_type='image/png')
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post('/api/edit-regions', status_code=201)
    def create_region(body: RegionRequest):
        source = asset_or_404(body.source_id)
        if source.get('kind') == 'edit_region':
            raise HTTPException(422, 'Choose an original image as the edit source.')
        try:
            region = save_region(settings.data_dir / 'regions', source,
                body.crop.model_dump(), body.mask, body.feather)
            store.put('assets', region)
            return region
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post('/api/select-object')
    def select_object(body: SelectionRequest):
        if not any(p.label == 1 for p in body.points):
            raise HTTPException(422, 'Add an include point inside the object first.')
        with manager.lock:
            if manager.active or any(j['status'] not in TERMINAL for j in store.all('jobs')):
                raise HTTPException(409, 'Wait for generation to finish before using automatic selection. Manual selection is available.')
            source = asset_or_404(body.source_id)
            if source.get('kind') == 'edit_region':
                raise HTTPException(422, 'Choose an original image as the selection source.')
            crop = body.crop.model_dump()
            key = hashlib.sha256(json.dumps([source['id'], crop], sort_keys=True).encode()).hexdigest()[:24]
            path = settings.data_dir / 'regions' / f'selector-input-{key}.png'
            try:
                if not path.is_file():
                    reference, _ = crop_reference(source, crop)
                    with reference:
                        reference.save(path)
                return selector.predict(path, [p.model_dump() for p in body.points])
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc

    @app.post('/api/select-object/release')
    def release_selector():
        selector.stop()
        return {'ok': True}

    @app.get('/api/assets/{asset_id}/mask')
    def region_mask(asset_id: str):
        region = asset_or_404(asset_id)
        if region.get('kind') != 'edit_region' or not Path(region['mask_path']).is_file():
            raise HTTPException(404, 'Mask not found.')
        return FileResponse(region['mask_path'], media_type='image/png')

    @app.get('/api/previews/{name}')
    def preview(name: str):
        if not all(c.isalnum() or c in '-.' for c in name) or not name.endswith('.jpg'):
            raise HTTPException(404)
        path = settings.data_dir / 'previews' / name
        if not path.is_file():
            raise HTTPException(404)
        return FileResponse(path, media_type='image/jpeg')

    @app.post('/api/upload', status_code=201)
    def upload(file: UploadFile = File(...)):
        # FastAPI runs this synchronous endpoint in a thread pool. Large image
        # preparation therefore cannot block live previews / status streams.
        try:
            asset = save_upload(settings.data_dir / 'uploads', file.file, file.filename)
            store.put('assets', asset)
            return asset
        except UploadTooLarge as exc:
            raise HTTPException(413, str(exc)) from exc
        except (UnidentifiedImageError, Image.DecompressionBombError) as exc:
            raise HTTPException(422, 'Choose a valid PNG, JPEG, or WebP image under 100 megapixels.') from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except OSError as exc:
            raise HTTPException(422, 'The image could not be read or saved. Check the image and available disk space.') from exc
        finally:
            file.file.close()

    @app.get('/api/workspace')
    def workspace():
        return store.get('state', 'workspace') or {'id': 'workspace', 'tabs': []}

    @app.put('/api/workspace')
    async def save_workspace(request: Request):
        raw = await request.body()
        if len(raw) > 1_000_000:
            raise HTTPException(413, 'Workspace is too large.')
        try:
            body = json.loads(raw)
        except ValueError as exc:
            raise HTTPException(422, 'Invalid workspace.') from exc
        if not isinstance(body, dict) or not isinstance(body.get('tabs'), list) or len(body['tabs']) > 30:
            raise HTTPException(422, 'Workspace supports up to 30 tabs.')
        body['id'] = 'workspace'
        previous = store.get('state', 'workspace') or {}
        stamp = body.get('updated_at')
        if not isinstance(stamp, (int, float)) or not 0 <= stamp < 10**15:
            stamp = time.time_ns() // 1_000_000
        body['updated_at'] = stamp
        if stamp < previous.get('updated_at', 0):
            return {'ok': True, 'stale': True}
        store.put('state', body)
        return {'ok': True}

    @app.post('/api/open-outputs')
    def open_outputs():
        if sys_platform_windows():
            os.startfile(settings.output_dir)
        return {'path': str(settings.output_dir)}

    app.mount('/', StaticFiles(directory=ROOT / 'frontend', html=True), name='frontend')
    return app


def sys_platform_windows():
    return os.name == 'nt'
