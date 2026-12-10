"""Generate unreviewed SAM3 semantic candidates with one image encoding per frame."""
import hashlib
import io
import json
import os
from pathlib import Path
import time

import boto3
import numpy as np
from PIL import Image
import torch
import transformers
from transformers import Sam3Model, Sam3Processor

root=Path('/scripts')
plan_bytes=(root/'seed-plan.json').read_bytes()
plan=json.loads(plan_bytes)
plan_hash=hashlib.sha256(plan_bytes).hexdigest()
shard=int(os.environ.get('JOB_COMPLETION_INDEX','0'))
work=Path('/work/seed')
work.mkdir()
s3=boto3.client('s3',endpoint_url=os.environ['S3_ENDPOINT_URL'])
bucket='ihv-cenic'
prefix=plan['output_prefix']


def sha_file(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def put_json(key,value):
    s3.put_object(Bucket=bucket,Key=prefix+key,Body=json.dumps(value,allow_nan=False).encode(),ContentType='application/json')


def final_masks(processor,output,sizes,threshold):
    rows=processor.post_process_instance_segmentation(output,threshold=threshold,mask_threshold=.50,target_sizes=sizes)[0]
    scores=rows['scores'].detach().numpy().reshape(-1)
    masks=rows['masks'].detach().numpy().astype(bool)
    if masks.ndim==4 and masks.shape[1]==1:
        masks=masks[:,0]
    if not len(scores):
        h,w=sizes[0]
        masks=np.zeros((0,h,w),bool)
    if len(masks)!=len(scores):
        raise ValueError('Mask and score counts differ')
    return masks,scores


def compose(named):
    labels=list(plan['prompts'])
    fore=np.stack([named[k] for k in labels if k!='shadow'])
    votes=fore.sum(axis=0)
    output=np.full(votes.shape,255,np.uint8)
    for name,mask in named.items():
        picked=(votes==0)&mask if name=='shadow' else (votes==1)&mask
        output[picked]=plan['class_ids'][name]
    return output,int((votes>1).sum())


def review_union(kind,masks,scores):
    height,width=masks.shape[1:]
    union=np.zeros((height,width),bool)
    accepted=[]
    rejected=0
    for order in np.argsort(-scores,kind='stable'):
        mask=masks[order]
        y,x=np.nonzero(mask)
        area=len(y)
        if not area:
            continue
        if len(accepted)==32:
            break
        if kind=='sprinkler_head' and (area>=.10*mask.size or (x.max()-x.min()+1>=.80*width and y.max()-y.min()+1>=.80*height and int(mask[:int(.35*height)].sum())>=512)):
            rejected+=1
            continue
        accepted.append(int(order))
        union |= mask
    return union,accepted,rejected


def main():
    torch.set_num_threads(8)
    model_dir=work/'model'
    model_dir.mkdir()
    expected=json.loads((root/'model-inventory.json').read_bytes())
    files=[]
    for item in expected:
        args={'VersionId':item['version_id']} if item['version_id'] else {}
        response=s3.head_object(Bucket=bucket,Key=item['key'],**args)
        if response['ETag']!=item['etag'] or response['ContentLength']!=item['bytes']:
            raise ValueError('SAM3 model source changed')
        local=model_dir/item['name']
        s3.download_file(bucket,item['key'],str(local),ExtraArgs=args)
        if local.stat().st_size!=item['bytes']:
            raise ValueError('Incomplete model mirror read')
        files.append({'name':item['name'],'sha256':sha_file(local)})
    processor=Sam3Processor.from_pretrained(model_dir,local_files_only=True)
    model=Sam3Model.from_pretrained(model_dir,local_files_only=True).eval()
    prompt_inputs={name:processor(text=prompt,return_tensors='pt') for name,prompt in plan['prompts'].items()}
    put_json(f'seed-shards/{shard:02d}-runtime.json',{'plan_sha256':plan_hash,'worker_sha256':sha_file(Path(__file__)),'model_files':files,'image':os.environ['RUNTIME_IMAGE'],'torch':torch.__version__,'transformers':transformers.__version__})
    frames=[row for row in plan['frames'] if row['seed_shard']==shard]
    stats=[]
    for row in frames:
        baseline=bool(plan.get('preflight'))
        tick=time.monotonic()
        ident=row['id']
        raw=s3.get_object(Bucket=bucket,Key=row['key'])['Body'].read()
        if hashlib.sha256(raw).hexdigest()!=row['sha256']:
            raise ValueError('Cohort image changed')
        image=Image.open(io.BytesIO(raw)).convert('RGB')
        sample=processor(images=image,return_tensors='pt')
        sizes=sample['original_sizes'].tolist()
        named={}
        summary={}
        with torch.inference_mode():
            vision=model.get_vision_features(pixel_values=sample.pixel_values)
            for kind,text in prompt_inputs.items():
                prediction=model(vision_embeds=vision,input_ids=text.input_ids,attention_mask=text.attention_mask)
                masks,scores=final_masks(processor,prediction,sizes,plan['score'])
                if baseline and kind=='vine_trunk':
                    full=processor(images=image,text=plan['prompts'][kind],return_tensors='pt')
                    direct=model(**full)
                    direct_masks,direct_scores=final_masks(processor,direct,sizes,plan['score'])
                    if not np.array_equal(masks,direct_masks) or not np.allclose(scores,direct_scores,atol=1e-7,rtol=1e-6):
                        raise ValueError('Cached vision changed SAM3 masks or confidence')
                    print(json.dumps({'cached_vision_parity':True,'matched_masks':len(masks)}),flush=True)
                    del direct,direct_masks,direct_scores
                named[kind],accepted,rejected=review_union(kind,masks,scores)
                summary[kind]={'accepted':len(accepted),'geometry_rejected':rejected,'total':len(scores),'top_score':float(scores.max()) if len(scores) else None}
                del prediction,masks,scores
            del vision
        combined,conflict=compose(named)
        png=io.BytesIO()
        Image.fromarray(combined).save(png,format='PNG')
        data=png.getvalue()
        s3.put_object(Bucket=bucket,Key=prefix+f'seed-maps/{ident}.png',Body=data,ContentType='image/png')
        result={'id':ident,'plan_sha256':plan_hash,'image_sha256':row['sha256'],'map_sha256':hashlib.sha256(data).hexdigest(),'proposal_counts':summary,'class_pixels':{name:int((combined==cid).sum()) for name,cid in plan['class_ids'].items()},'conflict_pixels':conflict,'time_seconds':round(time.monotonic()-tick,2),'reviewed':False}
        put_json(f'seed-records/{ident}.json',result)
        stats.append(result)
        print(json.dumps({'id':ident,'time_seconds':result['time_seconds'],'class_pixels':result['class_pixels']}),flush=True)
    put_json(f'seed-shards/{shard:02d}-complete.json',{'frames':len(stats),'plan_sha256':plan_hash,'ids':[row['id'] for row in stats]})


if __name__=='__main__':
    main()
