import base64
import io
import json
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageDraw

from backend.regions import blend_mask, composite_region
from tests.test_studio import studio, submit, wait


def upload(client, size=(1200, 900), orientation=None, mode='RGB'):
    image = Image.new(mode, size, (31, 65, 102, 117) if mode == 'RGBA' else (31, 65, 102))
    draw = ImageDraw.Draw(image)
    draw.rectangle((size[0]//2, 0, size[0]-1, size[1]-1), fill=(80, 155, 120, 191) if mode == 'RGBA' else (80, 155, 120))
    stream = io.BytesIO()
    if orientation:
        exif = Image.Exif(); exif[274] = orientation
        image.save(stream, format='JPEG', exif=exif)
    else:
        image.save(stream, format='PNG')
    image.close()
    response = client.post('/api/upload', files={'file': ('source.png', stream.getvalue(), 'image/png')})
    assert response.status_code == 201, response.text
    return response.json()


def mask_data(size=(200, 150), hole=True):
    mask = Image.new('L', size, 0)
    draw = ImageDraw.Draw(mask)
    draw.rectangle((20, 15, size[0]-21, size[1]-16), fill=255)
    if hole:
        draw.rectangle((size[0]//2-10, size[1]//2-10, size[0]//2+10, size[1]//2+10), fill=0)
    output = io.BytesIO(); mask.save(output, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(output.getvalue()).decode()


def region(client, source, **kwargs):
    response = client.post('/api/edit-regions', json={
        'source_id': source['id'], 'crop': {'x': .25, 'y': .25, 'width': .5, 'height': .5},
        'mask': mask_data(), 'feather': 12, **kwargs})
    assert response.status_code == 201, response.text
    return response.json()


def test_masked_edit_preserves_unpainted_pixels_and_full_size(studio):
    client, _, _ = studio
    source = upload(client, size=(2400, 1800))
    selection = region(client, source)
    assert selection['box'] == [600, 450, 1800, 1350]
    job = submit(client, 'masked', mode='edit', source_id=source['id'], region_id=selection['id'], width=768, height=576)
    assert job['source_path'] == selection['path']
    done = wait(client, job)
    assert done['status'] == 'complete', done
    result = client.get('/api/assets/' + done['asset_id']).json()
    assert (result['width'], result['height']) == (2400, 1800)
    assert result['region_id'] == selection['id']
    manifest = json.loads(Path(result['path']).with_suffix('.json').read_text())
    assert (manifest['width'], manifest['height']) == (2400, 1800)
    assert (manifest['model_width'], manifest['model_height']) == (768, 576)
    assert manifest['region']['box'] == selection['box']
    assert json.loads(Image.open(result['path']).info['ImAIge']) == manifest
    original = Image.open(source['path']).convert('RGB')
    full = Image.open(io.BytesIO(client.get(f'/api/assets/{result["id"]}/image?download=true').content)).convert('RGB')
    diff = ImageChops.difference(original, full)
    box = diff.getbbox()
    assert box and box[0] >= 600 and box[1] >= 450 and box[2] <= 1800 and box[3] <= 1350
    # The painted mask includes an unpainted hole at the crop's center.
    assert full.getpixel((1200, 900)) == original.getpixel((1200, 900))
    assert full.getpixel((900, 700)) != original.getpixel((900, 700))
    with blend_mask(selection, (1200, 900)) as mask:
        assert mask.getpixel((600, 450)) == 0
        assert 0 < mask.getextrema()[1] <= 255
        with diff.crop(selection['box']) as crop_diff:
            # Every pixel forbidden by the mask remains exactly unchanged.
            forbidden = mask.point(lambda value: 255 if value == 0 else 0)
            assert ImageChops.multiply(crop_diff, forbidden.convert('RGB')).getbbox() is None
    shown = Image.open(io.BytesIO(client.get(f'/api/assets/{result["id"]}/image').content))
    assert shown.size == (result['working_width'], result['working_height'])
    assert shown.width * shown.height <= 1024 * 1024


def test_crop_uses_native_original_not_downsampled_upload(studio):
    client, _, _ = studio
    source = upload(client, size=(7418, 5564))
    selection = region(client, source, crop={'x': .1, 'y': .1, 'width': .08, 'height': .08}, mask=None, feather=0)
    left, top, right, bottom = selection['box']
    assert (selection['width'], selection['height']) == (right-left, bottom-top)
    with Image.open(source['path']) as native, Image.open(selection['path']) as reference:
        assert ImageChops.difference(native.crop(selection['box']), reference).getbbox() is None
    patch = Image.new('RGB', (128, 128), 'red')
    with composite_region(patch, selection) as result:
        assert result.size == (7418, 5564)
        assert result.getpixel((left+1, top+1)) == (255, 0, 0)
        assert result.getpixel((left-1, top-1)) == (31, 65, 102)


def test_feathered_preview_and_transparent_original(studio):
    client, _, _ = studio
    source = upload(client, size=(600, 400), mode='RGBA')
    selection = region(client, source, mask=None, feather=20)
    with Image.new('RGB', (128, 128), '#ff0000') as patch:
        with composite_region(patch, selection) as result:
            assert result.mode == 'RGBA'
            assert result.getpixel((5, 5)) == (31, 65, 102, 117)
            assert result.getpixel((220, 170))[:3] == (255, 0, 0)
        with composite_region(patch, selection, preview=True) as preview:
            assert preview.size == (600, 400)
            assert preview.getpixel((5, 5)) == (31, 65, 102)
    with blend_mask(selection, (300, 200)) as mask:
        assert mask.getpixel((0, 100)) < mask.getpixel((10, 100)) < mask.getpixel((100, 100))


def test_regions_are_immutable_and_validate_source_and_masks(studio):
    client, _, settings = studio
    source = upload(client)
    first, second = region(client, source), region(client, source, feather=0)
    assert first['id'] != second['id'] and first['mask_path'] != second['mask_path']
    assert client.get(f'/api/assets/{first["id"]}/mask').status_code == 200
    other = upload(client)
    response = client.post('/api/jobs', json={'tab_id':'invalid','prompt':'change','mode':'edit','source_id':other['id'],'region_id':first['id']})
    assert response.status_code == 422
    before = set((settings.data_dir / 'regions').iterdir())
    empty = io.BytesIO(); Image.new('L', (20,20), 0).save(empty, format='PNG')
    data = 'data:image/png;base64,' + base64.b64encode(empty.getvalue()).decode()
    for kwargs in [dict(mask=data), dict(mask='not a PNG'), dict(crop={'x':.9,'y':0,'width':.5,'height':.5}),
                   dict(crop={'x':0,'y':0,'width':.0001,'height':.5}),
                   dict(crop={'x':0,'y':0,'width':.05,'height':1})]:
        response = client.post('/api/edit-regions', json={'source_id':source['id'], 'crop':{'x':0,'y':0,'width':.5,'height':.5}, **kwargs})
        assert response.status_code == 422, response.text
    assert set((settings.data_dir / 'regions').iterdir()) == before


def test_crop_preview_obeys_exif_orientation(studio):
    client, _, _ = studio
    source = upload(client, size=(120, 80), orientation=6)
    response = client.get(f'/api/assets/{source["id"]}/crop-preview?x=0&y=0&width=1&height=.5')
    assert response.status_code == 200
    assert Image.open(io.BytesIO(response.content)).size == (80, 60)
    assert client.get(f'/api/assets/{source["id"]}/crop-preview?x=nan&y=0&width=1&height=1').status_code == 422
