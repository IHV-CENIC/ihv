BUNDLE_SHA256='b76ca44d248a6855bff682c4141edd736601ed4e7f5bc593475dfc05066e6a52'
"""Activate only the verified September Big mission without changing historical batch state."""
from pathlib import Path
from datetime import datetime,timezone
import base64,fcntl,gzip,hashlib,json,urllib.request
from kubernetes import client,config
from kubernetes.client.exceptions import ApiException
from ingestion.live_catalog import LiveCatalogStore
from ingestion.pipeline import register_dataset
from ingestion.review_action_s3_transport import review_action_s3_client
from ingestion.direct_odm_metadata_job import ORIENTATION_PREFLIGHT_VERSION
from ingestion.direct_odm_batch_kubernetes import record_job_identity
from verify_preflight import verify_preflight
ROOT=Path('/var/lib/map-ingestion/reports/big-sets-20261027')
PAYLOAD=Path('/task/bundle.json.gz')
def atomic(path,value):
    temporary=path.with_name(path.name+'.tmp');temporary.write_text(json.dumps(value,indent=2)+'\n');temporary.replace(path)
def atomic_bytes(path,value):
    temporary=path.with_name(path.name+'.tmp');temporary.write_bytes(value);temporary.replace(path)
def gql(query,variables):
    request=urllib.request.Request('http://map-dagster-webserver:3000/graphql',data=json.dumps({'query':query,'variables':variables}).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request,timeout=30) as response:raw=response.read(1024**2+1)
    if len(raw)>1024**2:raise RuntimeError('Dagster validation response exceeds bound')
    result=json.loads(raw)
    if result.get('errors'):raise RuntimeError('Dagster config-validation query failed')
    return result['data']
def main():
    raw=gzip.decompress(PAYLOAD.read_bytes())
    if hashlib.sha256(raw).hexdigest()!=BUNDLE_SHA256:raise RuntimeError('frozen activation bundle changed')
    bundle=json.loads(raw)
    header_evidence=base64.b64decode(bundle['native_header_evidence_base64'],validate=True)
    if hashlib.sha256(header_evidence).hexdigest()!=bundle['approval']['candidates'][0]['native_header_review']['evidence_sha256']:raise RuntimeError('native header evidence digest differs from approval')
    config.load_incluster_config();batch=client.BatchV1Api();core=client.CoreV1Api()
    ROOT.parent.mkdir(parents=True,exist_ok=True)
    ROOT.mkdir(exist_ok=False)
    with (ROOT/'activation.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if (ROOT/'approval.json').exists():raise RuntimeError('scoped approval already exists; do not reactivate or overwrite it')
        metadata=batch.read_namespaced_job(bundle['metadata_job'],'ihv-cenic')
        if metadata.metadata.uid!=bundle['metadata_uid'] or metadata.status.succeeded!=1 or metadata.status.failed:raise RuntimeError('exact native metadata Job has not succeeded')
        pods=core.list_namespaced_pod('ihv-cenic',label_selector='batch.kubernetes.io/job-name='+bundle['metadata_job']).items
        if len(pods)!=1 or not any(x.uid==bundle['metadata_uid'] for x in pods[0].metadata.owner_references):raise RuntimeError('native metadata Pod identity unavailable')
        statuses=(pods[0].status.init_container_statuses or [])+(pods[0].status.container_statuses or [])
        if len(statuses)!=2 or any(c.state.terminated is None or c.state.terminated.exit_code!=0 for c in statuses):raise RuntimeError('native preflight containers did not both complete successfully')
        directory=Path('/native-evidence')/bundle['metadata_directory']
        expected_compressed=Path('/approved-inventory/source-inventory.json.gz').read_bytes()
        if hashlib.sha256(gzip.decompress(expected_compressed)).hexdigest()!=bundle['expected_inventory_sha256']:raise RuntimeError('mounted approved inventory differs from frozen activation bundle')
        verdict=verify_preflight(directory,expected_compressed,bundle['plan'])
        atomic(ROOT/'preflight-verification.json',verdict)
        preflight=ROOT/'preflight';preflight.mkdir(exist_ok=True)
        for name,identity in verdict['reports'].items():
            content=(directory/name).read_bytes()
            if hashlib.sha256(content).hexdigest()!=identity['sha256']:raise RuntimeError('native report changed during verified copy')
            target=preflight/name
            if target.exists() and target.read_bytes()!=content:raise RuntimeError('preflight destination already contains different bytes')
            target.write_bytes(content)
        job=bundle['processor_job'];name=job['metadata']['name']
        try:batch.read_namespaced_job(name,'ihv-cenic')
        except ApiException as error:
            if error.status!=404:raise
        else:raise RuntimeError('processor Job already exists; no unknown adoption or replacement')
        approval=bundle['approval'];entry=approval['candidates'][0]
        output=bundle['plan']['orthomosaic_products'][0]['ihv_storage_prefix'].rstrip('/')+'/'
        listed=review_action_s3_client(None).list_objects_v2(Bucket='ihv-cenic',Prefix=output,MaxKeys=1)
        if listed.get('Contents'):raise RuntimeError('new mission output prefix already contains objects')
        selector={'repositoryLocationName':'map_ingestion','repositoryName':'__repository__','pipelineName':'map_direct_odm_batch_job'}
        check=gql('query($p:PipelineSelector!,$c:RunConfigData!){isPipelineConfigValid(pipeline:$p,runConfigData:$c,mode:"default"){__typename ... on PipelineConfigValidationValid{pipelineName} ... on RunConfigValidationInvalid{errors{message}}}}',{'p':selector,'c':bundle['dagster_run_config']})['isPipelineConfigValid']
        if check.get('__typename')!='PipelineConfigValidationValid':raise RuntimeError('scoped Dagster run config rejected: '+json.dumps(check))
        store=LiveCatalogStore.from_env()
        store.connection.set_session(isolation_level='SERIALIZABLE')
        try:
            registered=[]
            for source in bundle['physical_sources']:
                store.connection.rollback()
                existing=store.dataset_queries.list()
                uri=source['storage_uri'].rstrip('/');matches=[x for x in existing if x.asset_class==source['asset_class'] and str(x.data.get('storage_uri','')).rstrip('/')==uri];ids=[x for x in existing if x.dataset_id==source['dataset_id']]
                if matches or ids:
                    if len(matches)!=1 or len(ids)!=1 or matches[0].dataset_id!=source['dataset_id'] or ids[0].data.get('storage_uri','').rstrip('/')!=uri:raise RuntimeError('physical source identity changed or is ambiguous')
                else:
                    saved=register_dataset(source,store);existing.append(saved);registered.append(saved.dataset_id)
            atomic(ROOT/'physical-source-registration.json',{'verified_source_ids':[x['dataset_id'] for x in bundle['physical_sources']],'new_source_ids':registered,'existing_source_records_rewritten':False})
        finally:store.close()
        for name,value in [('metadata-report.json',bundle['metadata_report']),('physical-source-report.json',bundle['physical_source_report'])]:atomic(ROOT/name,value)
        atomic_bytes(ROOT/'native-header-admission-evidence.json',header_evidence)
        atomic(ROOT/'activation.json',{'at':datetime.now(timezone.utc).isoformat(),'phase':'preflight_verified_sources_registered','metadata_uid':bundle['metadata_uid'],'processor_job':job['metadata']['name'],'bundle_sha256':BUNDLE_SHA256,'historical_approval_modified':False})
        created=batch.create_namespaced_job('ihv-cenic',job)
        if not created.metadata.uid:raise RuntimeError('processor creation response has no UID')
        readback=batch.read_namespaced_job(job['metadata']['name'],'ihv-cenic')
        if readback.metadata.uid!=created.metadata.uid:raise RuntimeError('processor Job UID changed after creation')
        actual=batch.api_client.sanitize_for_serialization(readback)['spec']['template']['spec']
        if actual!=bundle['processor_admitted_pod_spec']:raise RuntimeError('processor Pod specification differs from reviewed server dry run')
        execution=entry['execution'];record_job_identity(execution,job,stage='direct_odm');execution.update({'state':'local_odm_submitted','direct_odm_job_uid':created.metadata.uid,'odm_metadata_job_name':bundle['metadata_job'],'odm_metadata_job_namespace':'ihv-cenic','odm_metadata_job_uid':bundle['metadata_uid'],'odm_metadata_orientation_version':ORIENTATION_PREFLIGHT_VERSION,'report_paths':{'preflight_verification':str(ROOT/'preflight-verification.json')}})
        atomic(ROOT/'approval.json',approval)
        result={'at':datetime.now(timezone.utc).isoformat(),'phase':'processor_submitted','processor_job':job['metadata']['name'],'processor_uid':created.metadata.uid,'source_count':5,'spectral_images':8760,'historical_approval_modified':False,'batch_approval':str(ROOT/'approval.json')};atomic(ROOT/'activation.json',result);print(json.dumps(result),flush=True)
if __name__=='__main__':main()
