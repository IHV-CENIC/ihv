"""Restore a frozen cloud-history cohort while retaining its ten-minute average provenance."""
from pathlib import Path
import argparse,datetime,hashlib,json,os
from sensors.purpleair.influxdb_sink import line_protocol,write_telemetry
from sensors.thingsboard.thingsboard_device_telemetry import upload_telemetry
p=Path(__file__).resolve().parent;parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args();raw=(p/'records.json').read_bytes();assert hashlib.sha256(raw).hexdigest()=='4373401398a43fc435b4a7d287ab171b24b72217d166fa470f8a9440a6f123f5';records=json.loads(raw);assert len(records)==len({r['ts'] for r in records})==36
assert [r['ts'] for r in records]==list(range(1794207600000,1794229200000,600000))
for r in records:assert len(r['values'])==18 and r['values']['sensorIndex']=='286076' and r['values']['sampleAverageMinutes']==10 and 'uptimeSeconds' not in r['values']
serialized=('\n'.join(line_protocol(r) for r in records)+'\n').encode();assert hashlib.sha256(serialized).hexdigest()=='c838f1af0a2945cd30f19da7a53e2c6f3a24e6ec17c4105b8a127a94c6ca53d7'
assert os.environ['INFLUXDB_URL'].rstrip('/')=='http://nrp-thingsboard-influxdb-influxdb2.nrp-thingsboard.svc.cluster.local';assert os.environ['INFLUXDB_ORG']=='Iron Horse Vineyards' and os.environ['INFLUXDB_BUCKET']=='ihv';assert os.environ['THINGSBOARD_URL'].rstrip('/')=='https://tb.nrp-nautilus.io'
result={'mode':'apply' if args.apply else 'dry-run','records':36,'average_minutes':10,'source_timestamps_preserved':True,'unqualified_uptime_omitted':True,'line_protocol_sha256':hashlib.sha256(serialized).hexdigest(),'thingsboard_written':0,'influxdb_written':0}
def freshness():
 checked=datetime.datetime.fromisoformat(os.environ['RECOVERY_ABSENCE_CHECKED_AT']);age=(datetime.datetime.now(datetime.timezone.utc)-checked).total_seconds();assert checked.tzinfo is not None and 0<=age<=60,'Absence proof expired; no write permitted';proof=os.environ['RECOVERY_ABSENCE_PROOF_SHA256'];assert len(proof)==64 and all(c in '0123456789abcdef' for c in proof);result['absence_proof_sha256']=proof;result.setdefault('absence_check_ages_seconds',[]).append(age)
if args.apply:
 failures=[]
 try:
  freshness();result['thingsboard_written']=upload_telemetry(thingsboard_url=os.environ['THINGSBOARD_URL'],access_token=os.environ['THINGSBOARD_DEVICE_TOKEN'],records=records)
 except Exception as e:failures.append({'sink':'thingsboard','error_type':type(e).__name__})
 try:
  freshness();result['influxdb_written']=write_telemetry(influxdb_url=os.environ['INFLUXDB_URL'],org=os.environ['INFLUXDB_ORG'],bucket=os.environ['INFLUXDB_BUCKET'],token=os.environ['INFLUXDB_TOKEN'],records=records)
 except Exception as e:failures.append({'sink':'influxdb','error_type':type(e).__name__})
 result['failures']=failures
result['observed_at']=datetime.datetime.now(datetime.timezone.utc).isoformat();print(json.dumps(result),flush=True)
if args.apply:assert not result['failures'] and result['thingsboard_written']==result['influxdb_written']==36
