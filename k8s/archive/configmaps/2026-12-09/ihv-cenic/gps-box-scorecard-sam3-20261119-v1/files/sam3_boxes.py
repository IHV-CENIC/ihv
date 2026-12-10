"""Generate per-instance boxes from the frozen SAM3 text prompts."""
import hashlib
import io
import json
import os
from pathlib import Path

import boto3
import numpy as np
from PIL import Image
import torch
import transformers
from transformers import Sam3Model, Sam3Processor

bucket='ihv-cenic'
plan_path=Path('/scripts/plan.json')
plan=json.loads(plan_path.read_bytes())
shard=int(os.environ['JOB_COMPLETION_INDEX'])
s3=boto3.client('s3',endpoint_url=os.environ['S3_ENDPOINT_URL'])
prefix=plan['output_prefix']
work=Path('/work/sam3-boxes')
work.mkdir()
model_dir=work/'model'
model_dir.mkdir()

def sha(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file,'sha256').hexdigest()

def put(key,value):
    payload=json.dumps(value,allow_nan=False).encode()
    s3.put_object(Bucket=bucket,Key=prefix+key,Body=payload,ContentType='application/json')

inventory=json.loads(Path('/scripts/model-inventory.json').read_bytes())
files=[]
for item in inventory:
    kwargs={'VersionId':item['version_id']} if item['version_id'] else {}
    actual=s3.head_object(Bucket=bucket,Key=item['key'],**kwargs)
    assert actual['ETag']==item['etag'] and actual['ContentLength']==item['bytes']
    target=model_dir/item['name']
    s3.download_file(bucket,item['key'],str(target),ExtraArgs=kwargs)
    assert target.stat().st_size==item['bytes']
    files.append(dict(name=item['name'],sha256=sha(target)))
assert files==plan['sam3_model_files']
torch.set_num_threads(8)
model=Sam3Model.from_pretrained(model_dir,local_files_only=True).eval()
processor=Sam3Processor.from_pretrained(model_dir,local_files_only=True)
prompts={kind:processor(text=value,return_tensors='pt') for kind,value in plan['sam3']['prompts'].items()}
plan_sha=sha(plan_path)
put(f'sam3/shard-{shard:02d}-runtime.json',{'plan_sha256':plan_sha,'model_files':files,
    'worker_sha256':sha(Path(__file__)),'torch':torch.__version__,
    'transformers':transformers.__version__,'image':os.environ['RUNTIME_IMAGE'],
    'dtype':str(next(model.parameters()).dtype),'device':'cpu'})

ids=[]
for row in plan['frames']:
    if row['shard']!=shard:
        continue
    raw=s3.get_object(Bucket=bucket,Key=row['image_key'])['Body'].read()
    assert hashlib.sha256(raw).hexdigest()==row['image_sha256']
    with Image.open(io.BytesIO(raw)) as image:
        assert image.size==(1536,1536)
        sample=processor(images=image.convert('RGB'),return_tensors='pt')
    boxes={}
    with torch.inference_mode():
        vision=model.get_vision_features(pixel_values=sample.pixel_values)
        for kind,text in prompts.items():
            pred=model(vision_embeds=vision,input_ids=text.input_ids,attention_mask=text.attention_mask)
            result=processor.post_process_instance_segmentation(
                pred,threshold=plan['sam3']['retained_score'],mask_threshold=plan['sam3']['mask_score'],
                target_sizes=sample['original_sizes'].tolist())[0]
            scores=result['scores'].detach().numpy().reshape(-1)
            masks=result['masks'].detach().numpy().astype(bool)
            if masks.ndim==4 and masks.shape[1]==1:
                masks=masks[:,0]
            if len(scores):
                assert masks.shape==(len(scores),1536,1536)
            entries=[]
            for index,(mask,score) in enumerate(zip(masks,scores,strict=True)):
                y,x=np.nonzero(mask)
                if x.size:
                    entries.append({'box':[int(x.min()),int(y.min()),int(x.max())+1,int(y.max())+1],
                                    'score':float(score),'mask_pixels':int(x.size),'proposal':index})
            boxes[kind]=entries
            del pred,result,masks,scores
        del vision
    ident=row['id']
    put(f'sam3/{ident}.json',{'id':ident,'image_sha256':row['image_sha256'],'plan_sha256':plan_sha,'boxes':boxes})
    ids.append(ident)
    print(json.dumps({'frame':row['frame'],'counts':{kind:len(values) for kind,values in boxes.items()}}),flush=True)
put(f'sam3/shard-{shard:02d}-complete.json',{'plan_sha256':plan_sha,'ids':ids})
