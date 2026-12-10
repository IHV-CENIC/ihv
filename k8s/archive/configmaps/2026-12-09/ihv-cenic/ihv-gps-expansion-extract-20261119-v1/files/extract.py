"""Extract GPS-timed PNG candidates from immutable I360 video streams."""
from collections import defaultdict
from datetime import datetime,timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess

import boto3
from PIL import Image

ROOT = Path('/scripts')
plan_bytes = (ROOT/'candidates.json').read_bytes()
plan = json.loads(plan_bytes)
plan_hash = hashlib.sha256(plan_bytes).hexdigest()
prefix = plan['prefix']
s3 = boto3.client('s3',endpoint_url=os.environ['S3_ENDPOINT_URL'])
bucket = 'ihv-cenic'
shard = int(os.environ['JOB_COMPLETION_INDEX'])
frame_rows = [f for f in plan['frames'] if f['shard']==shard]


def get_hash(data):
    return hashlib.sha256(data).hexdigest()


def save(name, data, mime):
    s3.put_object(Bucket=bucket,Key=prefix+name,Body=data,ContentType=mime)


def extract(frame):
    # Generate a fresh, short-lived URL. Do not log arguments or FFmpeg stderr.
    key = frame['source_video']['Key']
    url = s3.generate_presigned_url('get_object',Params={'Bucket':bucket,'Key':key},ExpiresIn=120)
    args = ['ffmpeg','-nostdin','-v','info','-threads','2','-filter_threads','2','-rw_timeout','18000000','-copyts','-ss',str(frame['seek_seconds']),'-i',url,'-map',f"0:v:{frame['source_stream']}",'-vf','scale=1536:1536:flags=lanczos,showinfo','-frames:v','1','-threads','2','-f','image2pipe','-vcodec','png','-']
    try:
        process = subprocess.run(args,capture_output=True,timeout=45)
    except subprocess.TimeoutExpired:
        raise ValueError('video seek timeout') from None
    first = re.search(rb'pts_time:\s*([-+.0-9]+)',process.stderr)
    if process.returncode or not first or not process.stdout:
        raise ValueError('video decode failed')
    pts = float(first.group(1))
    difference = pts-frame['seek_seconds']
    if not -.002 <= difference<=.11:
        raise ValueError('decoded frame is too far from requested seek')
    frame_utc = round(frame['video_epoch_utc_ms']+pts*1000)
    delta = abs(frame_utc-frame['gps_utc_ms'])
    if delta>110:
        raise ValueError('decoded frame has no fix within 110 ms')
    raw = process.stdout
    with Image.open(io.BytesIO(raw)) as image:
        image.load()
        if image.size!=(1536,1536):
            raise ValueError('unexpected decoded image dimensions')
        image.thumbnail((280,280))
        preview = io.BytesIO()
        image.convert('RGB').save(preview,format='JPEG',quality=85)
    ident = frame['id']
    digest = get_hash(raw)
    file = f'{ident}-{digest[:12]}.png'
    relative = 'images/'+file
    save(relative,raw,'image/png')
    save('thumbs/'+ident+'.jpg',preview.getvalue(),'image/jpeg')
    return {**frame,'decoded_pts_seconds':pts,'decoded_time_utc':datetime.fromtimestamp(frame_utc/1000,timezone.utc).isoformat(),'gps_delta_ms':delta,'file':file,'key':prefix+relative,'sha256':digest,'size_bytes':len(raw),'status':'ok'}


def main():
    identities = {o['Key']:o for f in frame_rows for o in (f['source_video'],f['gps_source'])}
    for key,item in identities.items():
        remote = s3.head_object(Bucket=bucket,Key=key)
        if remote['ETag']!=item['ETag'] or remote['ContentLength']!=item['Size']:
            raise RuntimeError('Source identity changed before extraction')
    results = []
    for frame in frame_rows:
        for attempt in range(2):
            try:
                row = extract(frame)
                break
            except ValueError as error:
                row = {'id':frame['id'],'status':'rejected','failure':str(error)}
        results.append(row)
        encoded = json.dumps(row,allow_nan=False).encode()
        save(f"records/{frame['id']}.json",encoded,'application/json')
        print(json.dumps({'frame':frame['id'],'status':row['status'],'failure':row.get('failure')}),flush=True)
    save(f'shards/{shard}.json',json.dumps({'plan_sha256':plan_hash,'records':results},allow_nan=False).encode(),'application/json')


if __name__=='__main__':
    main()
