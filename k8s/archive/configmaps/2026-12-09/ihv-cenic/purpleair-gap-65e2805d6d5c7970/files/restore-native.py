"""Restore one frozen, previously absent PurpleAir cohort through its existing writer."""
from pathlib import Path
import argparse,datetime,hashlib,json,os
from sensors.purpleair.influxdb_sink import line_protocol,write_telemetry
p=Path(__file__).resolve().parent
parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
raw=(p/'records.json').read_bytes();assert hashlib.sha256(raw).hexdigest()=='c76be9c759330df8b377e6db25068a2d603e5640d2aee686dc9cb3c051d507be'
records=json.loads(raw);assert len(records)==582 and len({r['ts'] for r in records})==582
intervals=[(1794189600000,1794384000000),(1791723600000,1791730800000),(1791763200000,1791770400000)]
for r in records:
 assert len(r['values'])==25 and r['values']['sensorIndex']=='286076'
 assert any(a<=r['ts']<b for a,b in intervals)
serialized=('\n'.join(line_protocol(r) for r in records)+'\n').encode();assert hashlib.sha256(serialized).hexdigest()=='cb573cf850a93e35bc187ffe194aa7e6100eac2cf16cf68c08ee9de6697a1d60'
assert os.environ['INFLUXDB_URL'].rstrip('/')=='http://nrp-thingsboard-influxdb-influxdb2.nrp-thingsboard.svc.cluster.local'
assert os.environ['INFLUXDB_ORG']=='Iron Horse Vineyards' and os.environ['INFLUXDB_BUCKET']=='ihv'
assert os.environ['INFLUXDB_TOKEN']
result={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'mode':'apply' if args.apply else 'dry-run','records':len(records),'source_timestamps_preserved':True,'line_protocol_sha256':hashlib.sha256(serialized).hexdigest(),'thingsboard_writes':0,'influxdb_written':0}
if args.apply:
 checked=datetime.datetime.fromisoformat(os.environ['RECOVERY_ABSENCE_CHECKED_AT'])
 age=(datetime.datetime.now(datetime.timezone.utc)-checked).total_seconds()
 assert checked.tzinfo is not None and 0<=age<=60,'Absence check expired; no write permitted'
 proof=os.environ['RECOVERY_ABSENCE_PROOF_SHA256'];assert len(proof)==64 and all(c in '0123456789abcdef' for c in proof)
 result.update({'absence_check_age_seconds':age,'absence_proof_sha256':proof})
 result['influxdb_written']=write_telemetry(influxdb_url=os.environ['INFLUXDB_URL'],org=os.environ['INFLUXDB_ORG'],bucket=os.environ['INFLUXDB_BUCKET'],token=os.environ['INFLUXDB_TOKEN'],records=records)
 assert result['influxdb_written']==582
print(json.dumps(result),flush=True)
