"""Qualify endpoint-specific units and restore only frozen, absent uptime fields."""
from pathlib import Path
import argparse,datetime,hashlib,json,os
from sensors.purpleair import api_telemetry
from sensors.purpleair.influxdb_sink import line_protocol,write_telemetry
from sensors.thingsboard.thingsboard_device_telemetry import upload_telemetry
p=Path(__file__).resolve().parent
parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
raw=(p/'unit-plan.json').read_bytes();assert hashlib.sha256(raw).hexdigest()=='ec8dfa5aa382d29dcf03b1bb489b3a6ffb9893d5c6011e9f74ef4f293cf52fa9'
plan=json.loads(raw);assert plan['sensor_index']==286076
assert hashlib.sha256(Path(api_telemetry.__file__).read_bytes()).hexdigest()==plan['source_sha256']
projected={}
for case in plan['history_cases']:
 r=api_telemetry.historical_telemetry_record(case['row'],sensor_index=286076,average_minutes=case['average_minutes'])
 assert type(r['values']['uptimeSeconds']) is int and r['values']['uptimeSeconds']==case['expected_uptime_seconds']
 projected[r['ts']]=r
live=api_telemetry.api_telemetry_record(plan['live_case']['row'])
assert live['values']['uptimeSeconds']==plan['live_case']['expected_uptime_seconds']
records=[{'ts':t,'values':{'sensorIndex':'286076','uptimeSeconds':projected[t]['values']['uptimeSeconds']}} for t in plan['restore_timestamps_ms']]
assert records==plan['restore_records'] and len(records)==len({r['ts'] for r in records})==36
assert [r['ts'] for r in records]==list(range(1794207600000,1794229200000,600000))
assert all(set(r['values'])=={'sensorIndex','uptimeSeconds'} for r in records)
serialized=('\n'.join(line_protocol(r) for r in records)+'\n').encode()
assert os.environ['INFLUXDB_URL'].rstrip('/')=='http://nrp-thingsboard-influxdb-influxdb2.nrp-thingsboard.svc.cluster.local'
assert os.environ['INFLUXDB_ORG']=='Iron Horse Vineyards' and os.environ['INFLUXDB_BUCKET']=='ihv'
assert os.environ['THINGSBOARD_URL'].rstrip('/')=='https://tb.nrp-nautilus.io'
result={'mode':'apply' if args.apply else 'dry-run','api_module_sha256':plan['source_sha256'],'history_cases':len(plan['history_cases']),'verified_averages_minutes':sorted({c['average_minutes'] for c in plan['history_cases']}),'live_minutes_preserved':True,'records':36,'write_fields':['uptimeSeconds'],'source_timestamps_preserved':True,'line_protocol_sha256':hashlib.sha256(serialized).hexdigest(),'thingsboard_written':0,'influxdb_written':0}
def freshness():
 checked=datetime.datetime.fromisoformat(os.environ['RECOVERY_ABSENCE_CHECKED_AT']);age=(datetime.datetime.now(datetime.timezone.utc)-checked).total_seconds()
 assert checked.tzinfo is not None and 0<=age<=60,'Destination proof expired; no write permitted'
 proof=os.environ['RECOVERY_ABSENCE_PROOF_SHA256'];assert len(proof)==64 and all(c in '0123456789abcdef' for c in proof)
 result['absence_proof_sha256']=proof;result.setdefault('guard_ages_seconds',[]).append(age)
if args.apply:
 failures=[]
 try:
  freshness();tb_records=[{'ts':r['ts'],'values':{'uptimeSeconds':r['values']['uptimeSeconds']}} for r in records]
  result['thingsboard_written']=upload_telemetry(thingsboard_url=os.environ['THINGSBOARD_URL'],access_token=os.environ['THINGSBOARD_DEVICE_TOKEN'],records=tb_records)
 except Exception as e:failures.append({'sink':'thingsboard','error_type':type(e).__name__})
 try:
  freshness();result['influxdb_written']=write_telemetry(influxdb_url=os.environ['INFLUXDB_URL'],org=os.environ['INFLUXDB_ORG'],bucket=os.environ['INFLUXDB_BUCKET'],token=os.environ['INFLUXDB_TOKEN'],records=records)
 except Exception as e:failures.append({'sink':'influxdb','error_type':type(e).__name__})
 result['failures']=failures
result['observed_at']=datetime.datetime.now(datetime.timezone.utc).isoformat();print(json.dumps(result),flush=True)
if args.apply:assert not result['failures'] and result['thingsboard_written']==result['influxdb_written']==36
