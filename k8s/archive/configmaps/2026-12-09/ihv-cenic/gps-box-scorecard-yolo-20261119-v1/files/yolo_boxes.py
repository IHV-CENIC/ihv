"""Run public-training checkpoints on the same full test images."""
import hashlib
import json
import os
from pathlib import Path

import boto3
import torch
import ultralytics
from ultralytics import YOLO

bucket='ihv-cenic'
root=Path('/work/yolo-boxes')
root.mkdir()
plan_path=Path('/scripts/plan.json')
plan=json.loads(plan_path.read_bytes())
plan_sha=hashlib.sha256(plan_path.read_bytes()).hexdigest()
s3=boto3.client('s3',endpoint_url=os.environ['S3_ENDPOINT_URL'])
prefix=plan['output_prefix']

def put(key,value):
    s3.put_object(Bucket=bucket,Key=prefix+key,Body=json.dumps(value,allow_nan=False).encode(),ContentType='application/json')

paths=[]
for row in plan['frames']:
    p=root/(row['id']+'.png')
    s3.download_file(bucket,row['image_key'],str(p))
    assert hashlib.sha256(p.read_bytes()).hexdigest()==row['image_sha256']
    paths.append(p)
config=plan['yolo']
results={row['id']:{} for row in plan['frames']}
torch.set_num_threads(8)
for kind,entry in config['checkpoints'].items():
    p=root/(kind+'.pt')
    s3.download_file(bucket,entry['key'],str(p))
    with p.open('rb') as handle:
        assert hashlib.file_digest(handle,'sha256').hexdigest()==entry['sha256']
    model=YOLO(str(p))
    assert model.task=='detect' and len(model.names)==1
    for row,path in zip(plan['frames'],paths,strict=True):
        pred=model.predict(source=str(path),device='cpu',imgsz=config['imgsz'],conf=config['score'],
                           iou=config['nms_iou'],verbose=False)[0]
        assert pred.orig_shape==(1536,1536)
        assert all(cls==0 for cls in pred.boxes.cls.tolist())
        results[row['id']][kind]=[
            {'box':box,'score':score}
            for box,score in zip(pred.boxes.xyxy.tolist(),pred.boxes.conf.tolist(),strict=True)]
    print(kind,'completed',len(paths),flush=True)
put('yolo/predictions.json',{'plan_sha256':plan_sha,'worker_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    'image':os.environ['RUNTIME_IMAGE'],'device':'cpu','torch':torch.__version__,
    'ultralytics':ultralytics.__version__,'checkpoints':config['checkpoints'],
    'frames':[{'id':r['id'],'image_sha256':r['image_sha256'],'boxes':results[r['id']]} for r in plan['frames']]})
