"""Interactive CPU segmentation. stdout carries only JSON responses."""
import base64
import contextlib
import io
import json
import os
import sys
import traceback

from .worker import inference_lock


def run(channel):
    import torch
    import numpy as np
    from PIL import Image
    from transformers import Sam2Model, Sam2Processor
    torch.set_num_threads(min(8, os.cpu_count() or 4))
    model = processor = None
    cached_path = None
    embeddings = None
    for line in sys.stdin:
        try:
            job = json.loads(line)
            if model is None:
                processor = Sam2Processor.from_pretrained(job['model_path'], local_files_only=True)
                model = Sam2Model.from_pretrained(job['model_path'], local_files_only=True).eval().to('cpu')
            with Image.open(job['image_path']) as source:
                image = source.convert('RGB')
            points = [[[[p['x'] * (image.width-1), p['y'] * (image.height-1)] for p in job['points']]]]
            labels = [[[p['label'] for p in job['points']]]]
            inputs = processor(images=image, input_points=points, input_labels=labels, return_tensors='pt')
            with torch.inference_mode():
                if cached_path != job['image_path']:
                    embeddings = model.get_image_embeddings(inputs['pixel_values'])
                    cached_path = job['image_path']
                outputs = model(image_embeddings=embeddings, input_points=inputs['input_points'],
                    input_labels=inputs['input_labels'], multimask_output=True)
                masks = processor.post_process_masks(outputs.pred_masks, inputs['original_sizes'])[0][0]
            scores = outputs.iou_scores[0,0].tolist()
            candidates = []
            for index in sorted(range(len(scores)), key=lambda i:scores[i], reverse=True):
                array = masks[index].cpu().numpy().astype(np.uint8) * 255
                if not array.any():
                    continue
                mask = Image.fromarray(array)
                buffer = io.BytesIO(); mask.save(buffer, format='PNG')
                candidates.append({'mask':'data:image/png;base64,'+base64.b64encode(buffer.getvalue()).decode(),
                                   'score':round(scores[index],4)})
            if not candidates:
                raise ValueError('No area was found. Add an include point inside the object or use the lasso tools.')
            print(json.dumps({'masks': candidates, 'width': image.width, 'height': image.height}), file=channel, flush=True)
        except Exception as exc:
            traceback.print_exc()
            print(json.dumps({'error':str(exc)}), file=channel, flush=True)


if __name__ == '__main__':
    channel = sys.stdout
    # The same OS lock excludes generation/editing from other studio instances.
    with inference_lock(), contextlib.redirect_stdout(sys.stderr):
        run(channel)
