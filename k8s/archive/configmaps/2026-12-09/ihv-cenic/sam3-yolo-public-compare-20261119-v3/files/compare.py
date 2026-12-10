"""One dated model-agreement experiment. Neither model supplies reference truth."""

from __future__ import annotations

import hashlib
import io
import json
import math
import os
from pathlib import Path
import time


def box_iou(a, b):
    for box in (a, b):
        if len(box) != 4 or not all(math.isfinite(x) for x in box) or box[2] <= box[0] or box[3] <= box[1]:
            raise ValueError("Invalid XYXY box")
    overlap = max(0, min(a[2], b[2])-max(a[0], b[0])) * max(0, min(a[3], b[3])-max(a[1], b[1]))
    return overlap / ((a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - overlap)


def compare_boxes(yolo, sam3, threshold=0.5):
    for box in yolo+sam3:
        box_iou(box, box)
    matrix = [[box_iou(a,b) for b in sam3] for a in yolo]
    neighbors = [sorted((j for j,iou in enumerate(row) if iou >= threshold), key=lambda j:(-row[j],j)) for row in matrix]
    owner = {}
    def assign(i, seen):
        for j in neighbors[i]:
            if j in seen:
                continue
            seen.add(j)
            if j not in owner or assign(owner[j], seen):
                owner[j] = i
                return True
        return False
    for i in range(len(yolo)):
        assign(i,set())
    pairs = sorted([{"yolo":i,"sam3":j,"iou":matrix[i][j]} for j,i in owner.items()],key=lambda x:x["yolo"])
    n = len(pairs)
    total = len(yolo)+len(sam3)
    return {"yolo_count":len(yolo),"sam3_count":len(sam3),"matched":n,"yolo_only":len(yolo)-n,"sam3_only":len(sam3)-n,"pairs":pairs,"agreement":2*n/total if total else None,"both_empty":total==0}


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda:source.read(8*1024*1024),b""):
            h.update(block)
    return h.hexdigest()


def yolo_boxes(rows, width, height):
    boxes = []
    for cls,x,y,w,h,score in rows:
        if cls != 0 or not all(0<=v<=1 for v in (x,y,w,h,score)):
            raise ValueError("Invalid frozen YOLO prediction")
        box = [(x-w/2)*width,(y-h/2)*height,(x+w/2)*width,(y+h/2)*height]
        box_iou(box,box)
        boxes.append({"box":box,"score":score})
    return boxes


def font(size):
    from PIL import ImageFont
    try:
        return ImageFont.truetype("DejaVuSans.ttf",size)
    except OSError:
        return ImageFont.load_default(size=size)


def panel(image, entries, title, masks=None):
    import numpy as np
    from PIL import Image, ImageDraw
    view = image.convert("RGBA")
    if masks is not None:
        for entry in entries:
            mask = masks[entry["mask_index"]]
            rgba = np.zeros((image.height,image.width,4),dtype=np.uint8)
            rgba[mask] = (0,210,180,65)
            view = Image.alpha_composite(view,Image.fromarray(rgba))
    draw = ImageDraw.Draw(view)
    color = (0,220,180) if masks is not None else (245,85,60)
    for entry in entries:
        x1,y1,x2,y2 = entry["box"]
        draw.rectangle((x1,y1,x2,y2),outline=color,width=6)
        draw.text((x1,max(0,y1-45)),f'{entry["score"]:.2f}',fill=color,font=font(40),stroke_width=1,stroke_fill="black")
    tile = Image.new("RGB",(512,554),"#101820")
    tile.paste(view.convert("RGB").resize((512,512)),(0,42))
    ImageDraw.Draw(tile).text((8,10),title,fill="white",font=font(18))
    return tile


def main():
    import boto3
    import numpy as np
    from PIL import Image, ImageDraw
    import torch
    import transformers
    from transformers import Sam3Model, Sam3Processor

    bucket = "ihv-cenic"
    prefix = "_cvat/yolo/trials/public-transfer-20261118-v1/sam3-comparison-v3/"
    work = Path("/work/comparison")
    work.mkdir(parents=True,exist_ok=False)
    s3 = boto3.client("s3",endpoint_url=os.environ["S3_ENDPOINT_URL"])
    plan_path = Path("/scripts/plan.json")
    inventory_path = Path("/scripts/model-inventory.json")
    plan = json.loads(plan_path.read_text())
    inventory = json.loads(inventory_path.read_text())
    script_sha = sha(Path(__file__))
    plan_sha = sha(plan_path)

    def put_json(key, value):
        s3.put_object(Bucket=bucket,Key=prefix+key,Body=(json.dumps(value,indent=2,allow_nan=False)+"\n").encode(),ContentType="application/json")

    for source in (Path(__file__),plan_path,inventory_path):
        s3.upload_file(str(source),bucket,prefix+"inputs/"+source.name)
    put_json("progress.json",{"status":"downloading_model","completed_frames":0,"plan_sha256":plan_sha,"script_sha256":script_sha})
    model_dir = work/"model"
    model_dir.mkdir()
    model_files = []
    for item in inventory:
        head = s3.head_object(Bucket=bucket,Key=item["key"])
        if head["ETag"] != item["etag"] or head["ContentLength"] != item["bytes"] or head.get("VersionId") != item["version_id"]:
            raise ValueError("SAM3 source changed after the comparison was frozen")
        local = model_dir/item["name"]
        kwargs = {"VersionId":item["version_id"]} if item["version_id"] else {}
        s3.download_file(bucket,item["key"],str(local),ExtraArgs=kwargs)
        if local.stat().st_size != item["bytes"]:
            raise ValueError("Incomplete SAM3 model download")
        model_files.append({**item,"sha256":sha(local)})
    if not torch.cuda.is_available():
        raise RuntimeError("Comparison needs CUDA")
    torch.set_num_threads(4)
    model = Sam3Model.from_pretrained(model_dir,local_files_only=True).to("cuda").eval()
    processor = Sam3Processor.from_pretrained(model_dir,local_files_only=True)
    runtime = {"torch":torch.__version__,"transformers":transformers.__version__,"gpu":torch.cuda.get_device_name(0),"image":os.environ["RUNTIME_IMAGE"],"dtype":str(next(model.parameters()).dtype)}
    put_json("provenance.json",{"plan":plan,"plan_sha256":plan_sha,"script_sha256":script_sha,"model_files":model_files,"runtime":runtime,"role":"unreviewed_model_comparison","accuracy_measured":False})
    frames = []
    start = time.time()
    for index,source in enumerate(plan["frames"]):
        local = work/Path(source["key"]).name
        s3.download_file(bucket,source["key"],str(local))
        if sha(local) != source["sha256"]:
            raise ValueError("IHV image differs from the frozen YOLO input")
        image = Image.open(local).convert("RGB")
        w,h = image.size
        frame = {"frame":index,"source":source["key"],"source_sha256":source["sha256"],"width":w,"height":h,"classes":{}}
        sheet = Image.new("RGB",(1024,1140),"#101820")
        ImageDraw.Draw(sheet).text((8,8),f"Frame {index:02d}: independent candidates, not reference labels",fill="white",font=font(18))
        for row,(kind,prompt) in enumerate(plan["prompts"].items()):
            inputs = processor(images=image,text=prompt,return_tensors="pt").to("cuda")
            tick = time.time()
            with torch.inference_mode():
                outputs = model(**inputs)
                result = processor.post_process_instance_segmentation(outputs,threshold=plan["sam3_raw_threshold"],mask_threshold=plan["mask_threshold"],target_sizes=inputs["original_sizes"].tolist())[0]
            scores = result["scores"].detach().cpu().numpy().reshape(-1)
            masks = result["masks"].detach().cpu().numpy().astype(bool)
            del inputs,outputs,result
            if masks.ndim==4 and masks.shape[1]==1:
                masks=masks[:,0]
            if not len(scores):
                masks=np.zeros((0,h,w),dtype=bool)
            if masks.shape != (len(scores),h,w):
                raise ValueError(f"Unexpected SAM3 mask geometry: {masks.shape}")
            entries=[]
            for mask_index,(mask,score) in enumerate(zip(masks,scores,strict=True)):
                ys,xs=np.nonzero(mask)
                if not len(xs):
                    continue
                if not math.isfinite(float(score)) or not 0<=score<=1:
                    raise ValueError("Invalid SAM3 confidence")
                entries.append({"box":[int(xs.min()),int(ys.min()),int(xs.max())+1,int(ys.max())+1],"score":float(score),"mask_index":mask_index})
            yolo=yolo_boxes(source["yolo"][kind],w,h)
            selected=[e for e in entries if e["score"]>=plan["sam3_threshold"]]
            sensitivity={}
            for threshold in plan["sam3_sensitivity_thresholds"]:
                candidates=[e["box"] for e in entries if e["score"]>=threshold]
                sensitivity[f"{threshold:.2f}"]=compare_boxes([e["box"] for e in yolo],candidates,plan["matching_iou"])
            frame["classes"][kind]={"prompt":prompt,"sam3_candidates":entries,"yolo_candidates":yolo,"comparison":sensitivity[f'{plan["sam3_threshold"]:.2f}'],"sensitivity":sensitivity,"sam3_inference_and_postprocess_seconds":time.time()-tick}
            memory=io.BytesIO()
            np.savez_compressed(memory,packed_masks=np.packbits(masks,axis=-1),shape=np.array(masks.shape))
            s3.put_object(Bucket=bucket,Key=prefix+f"frames/{index:02d}-{kind}-masks.npz",Body=memory.getvalue())
            sheet.paste(panel(image,yolo,f"YOLO {kind}: {len(yolo)} boxes, score >=0.25"),(0,32+row*554))
            sheet.paste(panel(image,selected,f"SAM3 {kind}: {len(selected)} masks, score >=0.50",masks),(512,32+row*554))
            del masks
        overlay=work/f"frame-{index:02d}.jpg"
        sheet.save(overlay,quality=90)
        s3.upload_file(str(overlay),bucket,prefix+"overlays/"+overlay.name,ExtraArgs={"ContentType":"image/jpeg"})
        put_json(f"frames/{index:02d}.json",frame)
        frames.append(frame)
        put_json("progress.json",{"status":"comparing","completed_frames":len(frames),"total_frames":len(plan["frames"]),"plan_sha256":plan_sha,"script_sha256":script_sha})
        print(json.dumps({"completed_frames":len(frames),"counts":{k:v["comparison"] for k,v in frame["classes"].items()}}),flush=True)
    summaries={}
    for kind in plan["prompts"]:
        summaries[kind]={}
        for threshold in plan["sam3_sensitivity_thresholds"]:
            key=f"{threshold:.2f}"
            cells=[f["classes"][kind]["sensitivity"][key] for f in frames]
            totals={name:sum(c[name] for c in cells) for name in ("yolo_count","sam3_count","matched","yolo_only","sam3_only")}
            denominator=totals["yolo_count"]+totals["sam3_count"]
            summaries[kind][key]={**totals,"both_empty_frames":sum(c["both_empty"] for c in cells),"agreement":2*totals["matched"]/denominator if denominator else None}
    output={"status":"complete","role":"unreviewed_model_comparison","accuracy_measured":False,"frames":len(frames),"primary_sam3_threshold":plan["sam3_threshold"],"summary":summaries,"runtime":runtime,"elapsed_seconds":time.time()-start,"plan_sha256":plan_sha,"script_sha256":script_sha,"limits":["Agreement is not accuracy. Neither model is reference truth.","YOLO and SAM3 confidence scales are not calibrated to each other.","Compare YOLO boxes with tight boxes of SAM3 masks, not segmentation IoU.","These24 repeated-view frames represent one capture, not independent vineyard coverage.","Leaf disease classification is not compared with SAM3 leaf outlines."]}
    put_json("summary.json",output)
    print(json.dumps(output,indent=2),flush=True)


if __name__=="__main__":
    main()
