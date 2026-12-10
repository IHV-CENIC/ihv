"""Save per-instance SAM3 mask proposals for one frozen GPS cohort shard."""
import hashlib
import io
import json
import os
from pathlib import Path

import boto3
import numpy as np
from PIL import Image, ImageDraw
import torch
import transformers
from transformers import Sam3Model, Sam3Processor


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    bucket = 'ihv-cenic'
    shard = int(os.environ['JOB_COMPLETION_INDEX'])
    root = Path('/scripts')
    plan_path = root/'plan.json'
    plan = json.loads(plan_path.read_bytes())
    output = plan['prefix']
    plan_hash = digest(plan_path)
    worker_hash = digest(Path(__file__))
    work = Path('/work/label')
    work.mkdir()
    s3 = boto3.client('s3', endpoint_url=os.environ['S3_ENDPOINT_URL'])

    def put_json(key, data):
        s3.put_object(Bucket=bucket, Key=output+key, Body=json.dumps(data,allow_nan=False).encode(), ContentType='application/json')

    frames = [r for r in plan['frames'] if r['shard'] == shard]
    if not frames:
        raise ValueError('Empty shard')
    model_dir = work/'model'
    model_dir.mkdir()
    model_files = []
    for item in json.loads((root/'model-inventory.json').read_bytes()):
        args = {'VersionId':item['version_id']} if item['version_id'] else {}
        head = s3.head_object(Bucket=bucket,Key=item['key'],**args)
        if head['ETag'] != item['etag'] or head['ContentLength'] != item['bytes']:
            raise ValueError('Model mirror changed')
        local = model_dir/item['name']
        s3.download_file(bucket,item['key'],str(local),ExtraArgs=args)
        if local.stat().st_size != item['bytes']:
            raise ValueError('Incomplete model download')
        model_files.append({'name':item['name'],'sha256':digest(local)})
    torch.set_num_threads(8)
    processor = Sam3Processor.from_pretrained(model_dir, local_files_only=True)
    model = Sam3Model.from_pretrained(model_dir,local_files_only=True).to('cpu').eval()
    put_json(f'shards/{shard:02d}-runtime.json',{'plan_sha256':plan_hash,'worker_sha256':worker_hash,'model_files':model_files,'torch':torch.__version__,'transformers':transformers.__version__,'image':os.environ['RUNTIME_IMAGE']})
    stats = []
    for frame in frames:
        frame_id = frame['id']
        local = work/'image.png'
        s3.download_file(bucket,plan['image_prefix']+'images/'+frame['file'],str(local))
        if digest(local) != frame['sha256']:
            raise ValueError('Image SHA mismatch')
        image = Image.open(local).convert('RGB')
        width,height = image.size
        top = plan['crop_top_row']
        cropped = image.crop((0,top,width,height))
        sheet = Image.new('RGB',(3*400,2*432),'#171b20')
        arrays = {}
        classes = {}
        for index,(label,prompt) in enumerate(plan['prompts'].items()):
            inputs = processor(images=cropped,text=prompt,return_tensors='pt').to('cpu')
            with torch.inference_mode():
                prediction = model(**inputs)
                results = processor.post_process_instance_segmentation(prediction,threshold=plan['score_threshold'],mask_threshold=plan['mask_threshold'],target_sizes=inputs['original_sizes'].tolist())[0]
            scores = results['scores'].detach().cpu().numpy().reshape(-1)
            masks = results['masks'].detach().cpu().numpy().astype(bool)
            del inputs,prediction,results
            if masks.ndim == 4 and masks.shape[1] == 1:
                masks = masks[:,0]
            if len(scores):
                assert masks.shape == (len(scores),height-top,width)
                masks = np.pad(masks,((0,0),(top,0),(0,0)))
            if not len(scores):
                masks = np.zeros((0,height,width),dtype=bool)
            if masks.shape != (len(scores),height,width):
                raise ValueError(f'Unexpected mask geometry: {masks.shape}')
            selected = []
            entries = []
            draw_image = image.copy()
            draw = ImageDraw.Draw(draw_image)
            for candidate in np.argsort(-scores,kind='stable'):
                y,x = np.nonzero(masks[candidate])
                if not len(x):
                    continue
                if len(entries) == plan['max_instances_per_class']:
                    break
                corners = [int(x.min()),int(y.min()),int(x.max())+1,int(y.max())+1]
                score = float(scores[candidate])
                entries.append({'index':len(entries),'score':score,'box_xyxy_exclusive':corners,'area':len(x)})
                selected.append(candidate)
                draw.rectangle(corners,outline='#32e5c3',width=5)
            arrays[label] = np.packbits(masks[selected],axis=-1)
            classes[label] = {'prompt':prompt,'instances':entries,'raw_candidates':int(len(scores))}
            tile_x = index % 3 * 400
            tile_y = index // 3 * 432
            sheet.paste(draw_image.resize((400,400)),(tile_x,tile_y+32))
            ImageDraw.Draw(sheet).text((tile_x+8,tile_y+8),f'{label}: {len(entries)} SAM3 proposals',fill='white')
        sheet.paste(image.resize((400,400)),(800,464))
        ImageDraw.Draw(sheet).text((808,440),f'{frame_id}: input',fill='white')
        binary = io.BytesIO()
        np.savez_compressed(binary,**arrays)
        s3.put_object(Bucket=bucket,Key=output+f'masks/{frame_id}.npz',Body=binary.getvalue())
        preview = io.BytesIO()
        sheet.save(preview,format='JPEG',quality=89)
        s3.put_object(Bucket=bucket,Key=output+f'overlays/{frame_id}.jpg',Body=preview.getvalue(),ContentType='image/jpeg')
        record = {'id':frame_id,'width':width,'height':height,'image_sha256':frame['sha256'],'plan_sha256':plan_hash,'reviewed':False,'classes':classes}
        put_json(f'labels/{frame_id}.json',record)
        counts = {label:len(value['instances']) for label,value in classes.items()}
        stats.append({'id':frame_id,'counts':counts})
        print(json.dumps({'shard':shard,'frame':frame_id,'counts':counts}),flush=True)
    put_json(f'shards/{shard:02d}-complete.json',{'frames':stats,'plan_sha256':plan_hash})


if __name__ == '__main__':
    main()
