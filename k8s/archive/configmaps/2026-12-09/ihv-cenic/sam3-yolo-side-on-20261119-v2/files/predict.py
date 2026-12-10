"""Freeze new-image predictions with the already selected public-only checkpoints."""
import hashlib,json,os
from pathlib import Path
import boto3,torch,ultralytics
from ultralytics import YOLO
root=Path('/work/side-on-yolo');root.mkdir(exist_ok=False)
prefix='_cvat/yolo/trials/public-transfer-20261118-v1/'
s=boto3.client('s3',endpoint_url=os.environ['S3_ENDPOINT_URL'])
plan=json.loads(Path('/scripts/input-plan.json').read_text())
paths=[]
for i,rec in enumerate(plan['frames']):
 p=root/f'{i:02d}.png';s.download_file('ihv-cenic',rec['key'],str(p))
 if hashlib.sha256(p.read_bytes()).hexdigest()!=rec['sha256']:raise ValueError('Source image SHA mismatch')
 paths.append(p);rec['yolo']={}
for kind,expected in plan['checkpoint_hashes'].items():
 p=root/f'{kind}.pt';s.download_file('ihv-cenic',prefix+kind+'/attempt-v3/selected.pt',str(p))
 if hashlib.sha256(p.read_bytes()).hexdigest()!=expected:raise ValueError('Checkpoint SHA mismatch')
 model=YOLO(str(p));torch.set_num_threads(8)
 for rec,img in zip(plan['frames'],paths,strict=True):
  result=model.predict(source=str(img),device='cpu',imgsz=960,conf=.25,iou=.7,verbose=False)[0]
  rec['yolo'][kind]=[[float(c),*map(float,box),float(score)] for c,box,score in zip(result.boxes.cls.tolist(),result.boxes.xywhn.tolist(),result.boxes.conf.tolist(),strict=True)]
plan['yolo_runtime']={'image':os.environ['RUNTIME_IMAGE'],'torch':torch.__version__,'ultralytics':ultralytics.__version__,'device':'cpu','imgsz':960,'conf':.25,'nms_iou':.7}
body=(json.dumps(plan,indent=2,allow_nan=False)+'\n').encode()
Path('/work/plan.json').write_bytes(body)
s.put_object(Bucket='ihv-cenic',Key=prefix+'side-on-comparison-v2/inputs/yolo-plan.json',Body=body,ContentType='application/json')
print(json.dumps({'status':'yolo_complete','frames':len(plan['frames']),'plan_sha256':hashlib.sha256(body).hexdigest()}),flush=True)
