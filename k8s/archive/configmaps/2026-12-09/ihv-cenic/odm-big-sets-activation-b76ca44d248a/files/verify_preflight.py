"""Independently bind all six native preflight reports to the approved source bytes."""
from collections import Counter,defaultdict
from pathlib import Path
import gzip,hashlib,json,re,math
from ingestion.direct_odm_rtk_summary import bind_published_rtk_summary

def verify_preflight(directory,expected_compressed,plan):
    directory=Path(directory);expected_raw=gzip.decompress(expected_compressed);expected=json.loads(expected_raw)
    names=['images.json','odm-metadata-source-sha256.json','odm-input-family-review.json','odm-orientation-review.json','odm-source-rtk-summary.json','odm-source-inventory-review.json']
    blobs={}
    for name in names:
        path=directory/name
        if not path.is_file() or not 0<path.stat().st_size<=64*1024**2:raise RuntimeError('native preflight report missing or exceeds bound: '+name)
        blobs[name]=path.read_bytes()
    values={name:json.loads(raw) for name,raw in blobs.items()};manifest=values['odm-metadata-source-sha256.json'];cache=values['images.json'];gate=values['odm-source-inventory-review.json'];families=values['odm-input-family-review.json'];orientation=values['odm-orientation-review.json']
    if manifest.get('schema')!=1 or manifest.get('photos')!=len(expected) or manifest.get('cache_sha256')!=hashlib.sha256(blobs['images.json']).hexdigest():raise RuntimeError('native metadata cache binding failed')
    if manifest.get('rtk_summary_sha256')!=hashlib.sha256(blobs['odm-source-rtk-summary.json']).hexdigest():raise RuntimeError('native RTK summary binding failed')
    expected_by_name={row['name']:row for row in expected}
    if len(expected_by_name)!=len(expected) or not isinstance(cache,list) or Counter(x['filename'] for x in cache)!=Counter(expected_by_name.keys()):raise RuntimeError('native parsed image inventory differs from approved files')
    if gate.get('status')!='passed' or gate.get('approved_inventory_sha256')!=hashlib.sha256(expected_raw).hexdigest():raise RuntimeError('native source-inventory gate did not pass')
    source_rows=manifest.get('files');gate_rows=gate.get('files')
    if not isinstance(source_rows,list) or not isinstance(gate_rows,list):raise RuntimeError('native byte evidence malformed')
    source_by_name={row[0]:row for row in source_rows};gate_by_name={row['name']:row for row in gate_rows}
    if len(source_by_name)!=len(source_rows) or set(source_by_name)!=set(expected_by_name) or len(gate_by_name)!=len(gate_rows) or set(gate_by_name)!=set(expected_by_name):raise RuntimeError('native byte evidence filename inventory differs')
    for name,row in expected_by_name.items():
        file_row=source_by_name[name];actual=gate_by_name[name]
        if len(file_row)!=3 or file_row[1]!=row['size'] or re.fullmatch('[0-9a-f]{64}',str(file_row[2])) is None:raise RuntimeError('native source manifest size or hash malformed')
        if any(actual.get(key)!=row[key] for key in ['source_member','key','name','size','etag']):raise RuntimeError('native source-member attribution differs')
        if actual.get('content_md5')!=row['etag'].strip('"') or actual.get('sha256')!=file_row[2]:raise RuntimeError('native source content binding differs')
    count=len(expected);family_count=count//4
    if families.get('schema')!=1 or families.get('asset_class')!='drone_multispectral' or count%4 or families.get('photos')!=count or families.get('complete_four_band_families')!=family_count or families.get('spectral_photos')!=count or families.get('multispectral_processing_status')!='eligible' or families.get('incomplete_families')!=[] or families.get('unexpected_photos')!=[] or families.get('paired_rgb_photos')!=0 or families.get('rgb_only_photos')!=[]:raise RuntimeError('native four-band family review failed')
    if orientation.get('schema')!=1 or orientation.get('photos')!=count or orientation.get('max_nadir_pitch_degrees')!=10 or orientation.get('unknown_pitch')!=[] or orientation.get('non_nadir')!=[]:raise RuntimeError('native orientation review failed')
    parsed_families=defaultdict(Counter)
    for photo in cache:
        uid=photo.get('capture_uuid');band=photo.get('band_name');pitch=photo.get('pitch')
        if not isinstance(uid,str) or not uid or band not in {'Green','Red','RedEdge','NIR'}:raise RuntimeError('native cached family identity invalid')
        if type(pitch) not in (int,float) or not math.isfinite(pitch) or abs(pitch)>10:raise RuntimeError('native cached orientation invalid')
        parsed_families[uid][band]+=1
    if len(parsed_families)!=family_count or any(bands!=Counter({'Green':1,'Red':1,'RedEdge':1,'NIR':1}) for bands in parsed_families.values()):raise RuntimeError('native cache families differ from review')
    bound=bind_published_rtk_summary(plan,bytes_loader=lambda uri:blobs['odm-metadata-source-sha256.json'] if uri.endswith('odm-metadata-source-sha256.json') else blobs['odm-source-rtk-summary.json'])
    return {'qualified':True,'spectral_files':count,'complete_four_band_families':family_count,'source_members':sorted({row['source_member'] for row in expected}),'full_source_bytes':sum(row['size'] for row in expected),'reports':{name:{'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()} for name,raw in blobs.items()},'source_rtk_summary':bound['orthomosaic_products'][0]['processing_metadata']['source_rtk_summary'],'absolute_accuracy_qualified':False}
