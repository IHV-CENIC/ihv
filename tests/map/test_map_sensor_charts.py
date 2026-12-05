"""Exercise public chart units, gaps, selection and source summaries through their owner."""

from pathlib import Path
import re
import subprocess

import pytest

ROOT = Path(__file__).parents[2]
SCRIPT = r"""
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const {EARLIER_WINDOW_DAYS, MAX_COMPARED_SENSORS, focusedSensors, sensorChartModel,
 sensorChartMeasurements, sensorChartProjection} = await import(
 pathToFileURL(process.cwd() + '/map/frontend/src/sensorChart.ts'));
const {aggregateSensorHistory} = await import(
 pathToFileURL(process.cwd() + '/map/frontend/src/sensorHistoryAggregation.ts'));
const a='sensor-0123456789abcdef01234567';
const b='sensor-1123456789abcdef01234567';
const selection={measurement:'matric_potential_kpa',
 start:'2026-10-28T00:00:00Z',stop:'2026-10-28T01:00:00Z'};
// One loaded minute with one reading at the given source time.
const one=(start,value,time=start)=>({start,count:1,mean:value,min:value,max:value,
 firstTime:time,lastTime:time,lastValue:value});
const series=(sensor,buckets,identity={})=>({sensor,device_name:null,block:null,label:null,
 ...identity,buckets});
const input={selection,intervalSeconds:60,fetchedAt:'2026-10-28T01:05:00Z',series:[
 series(a,[one('2026-10-28T00:01:00Z',-30,'2026-10-28T00:01:00.123456789Z'),
  one('2026-10-28T00:46:00Z',-10,'2026-10-28T00:46:00.123456789Z')]),
 series(b,[one('2026-10-28T00:16:00Z',-20)]),
]};
const history=aggregateSensorHistory(input,15*60_000);
const DAY=24*60*60_000;
// One window the given number of days before the loaded window.
const earlier=(days,items=[],extra={})=>aggregateSensorHistory({...input,series:items,
 selection:{...selection,start:new Date(Date.parse(selection.start)-days*DAY).toISOString(),
 stop:new Date(Date.parse(selection.stop)-days*DAY).toISOString(),...extra}},15*60_000);
CASE_BODY
"""
CASES = {
    "verified_units_and_unknown_measurements": """
const available=sensorChartMeasurements(['temperature','matric_potential_kpa',
 'purpleair_temperature_f','atmos_air_temperature_c']);
assert.deepEqual(new Set(available.map(m=>m.id)),new Set(['matric_potential_kpa',
 'purpleair_temperature_f','atmos_air_temperature_c']));
assert.equal(available.find(m=>m.id==='purpleair_temperature_f').unit,'°F');
assert.equal(available.find(m=>m.id==='atmos_air_temperature_c').unit,'°C');
assert.throws(()=>sensorChartModel({...history,selection:{...selection,measurement:'temperature'}},[a],'mean'),/unit/i);
""",
    "missing_intervals_remain_disconnected": """
const model=sensorChartModel(history,[a],'mean');
assert.equal(model.measurement.unit,'kPa');
assert.equal(model.series[0].connectNulls,false);
assert.equal(model.series[0].showSymbol,true);
assert.deepEqual(model.series[0].data,[
 [Date.parse('2026-10-28T00:00:00Z'),-30],
 [Date.parse('2026-10-28T00:15:00Z'),null],
 [Date.parse('2026-10-28T00:30:00Z'),null],
 [Date.parse('2026-10-28T00:45:00Z'),-10],
]);
assert.equal(model.rows[0].lastTime,'2026-10-28T00:46:00.123456789Z');
assert.equal(model.rows[0].count,2);
assert.equal(model.rows[0].min,-30);
assert.equal(model.rows[0].max,-10);
assert.equal(model.rows[0].missingFinalInterval,false);
assert.equal(sensorChartModel(history,[b],'mean').rows[0].missingFinalInterval,true);
""",
    "colors_and_identity_survive_filtering": """
const both=sensorChartModel(history,[a,b],'max');
const only=sensorChartModel(history,[b],'min');
assert.equal(only.series[0].id,b);
assert.equal(only.series[0].name,b);
assert.equal(only.series[0].itemStyle.color,both.series.find(s=>s.id===b).itemStyle.color);
assert.equal(only.rows[0].color,only.series[0].itemStyle.color);
assert.deepEqual(sensorChartModel(history,[],'mean').series,[]);
""",
    "statistics_change_without_mutating_history": """
const before=JSON.stringify(history);
const changed=structuredClone(history);
changed.series[0].points[0]={...changed.series[0].points[0],count:2,mean:-25,min:-30,max:-20};
assert.equal(sensorChartModel(changed,[a],'mean').series[0].data[0][1],-25);
assert.equal(sensorChartModel(changed,[a],'min').series[0].data[0][1],-30);
assert.equal(sensorChartModel(changed,[a],'max').series[0].data[0][1],-20);
assert.equal(JSON.stringify(history),before);
assert.throws(()=>sensorChartModel(history,[a],'sum'),/statistic/i);
""",
    "fetch_time_and_empty_series_stay_explicit": """
const model=sensorChartModel(history,[a],'mean');
assert.equal(model.fetchedAt,'2026-10-28T01:05:00Z');
const empty=aggregateSensorHistory({...input,series:[]},15*60_000);
assert.deepEqual(sensorChartModel(empty,[],'mean').rows,[]);
assert.throws(()=>sensorChartModel(history,['sensor-000000000000000000000000'],'mean'),/sensor/i);
assert.throws(()=>sensorChartModel(history,[a,a],'mean'),/sensor/i);
""",
    "inventory_labels_name_series_and_rows": """
const device={device_name:'SDI-12-LS-US915-1',block:'P',label:'Soil Matric Sensor - P'};
const named=aggregateSensorHistory({...input,series:input.series.map(
 s=>s.sensor===a?{...s,...device}:s)},15*60_000);
const model=sensorChartModel(named,[a,b],'mean');
assert.equal(model.series.find(s=>s.id===a).name,'Soil Matric Sensor - P · '+a);
assert.equal(model.series.find(s=>s.id===b).name,b);
const expected={name:'SDI-12-LS-US915-1',block:'P',label:'Soil Matric Sensor - P'};
assert.deepEqual(model.rows.find(r=>r.sensor===a).device,expected);
assert.equal(model.rows.find(r=>r.sensor===b).device,null);
assert.deepEqual(model.availableSensors.find(s=>s.sensor===a).device,expected);
""",
    "focus_selects_only_matching_map_devices": """
const sensors=Array.from({length:10},(_,i)=>'sensor-'+i.toString(16).padStart(24,'0'));
const loaded=sensors.map((sensor,i)=>series(sensor,[],{device_name:i?'SE0X-LS-'+(i%3):null}));
assert.deepEqual(focusedSensors(loaded,null),sensors);
assert.deepEqual(focusedSensors(loaded,['SE0X-LS-0']),[sensors[3],sensors[6],sensors[9]]);
assert.deepEqual(focusedSensors(loaded,['SE0X-LS-0','SE0X-LS-1','SE0X-LS-2']),sensors.slice(1));
assert.deepEqual(focusedSensors(loaded,['EM300-DI']),[]);
assert.deepEqual(focusedSensors([...loaded].reverse(),['SE0X-LS-2']),[sensors[2],sensors[5],sensors[8]]);
assert.equal(MAX_COMPARED_SENSORS,8);
const {sensorHistoryFocus}=await import(
 pathToFileURL(process.cwd()+'/map/frontend/src/mapSensorPresentation.ts'));
const feature=(influx_device_id)=>({enabled:true,feature:{properties:{influx_device_id}}});
const group=[feature(' B '),feature('A'),feature('A'),feature('')];
assert.deepEqual(sensorHistoryFocus('P sensors',group),{title:'P sensors',devices:['A','B']});
""",
    "comparison_has_an_explicit_series_bound": """
const sensors=Array.from({length:9},(_,i)=>'sensor-'+i.toString(16).padStart(24,'0'));
const many=aggregateSensorHistory({...input,
 series:sensors.map(sensor=>series(sensor,[one('2026-10-28T00:01:00Z',-30)]))},15*60_000);
assert.equal(sensorChartModel(many,sensors.slice(0,8),'mean').series.length,8);
assert.throws(()=>sensorChartModel(many,sensors,'mean'),/eight/i);
""",
    "earlier_window_overlays_as_dashed_shifted_series": """
const week=earlier(7,[series(a,[one('2026-10-21T00:02:00Z',-40)])]);
const model=sensorChartModel(history,[a,b],'mean',{history:week,offsetDays:7});
assert.deepEqual(model.series.map(s=>s.id),[a,b,a+':earlier']);
const current=model.series[0];
const dashed=model.series[2];
assert.equal(dashed.lineStyle.type,'dashed');
assert.equal(dashed.lineStyle.color,current.lineStyle.color);
assert.equal(dashed.name,current.name+' · 7 days earlier');
assert.equal(dashed.connectNulls,false);
assert.deepEqual(dashed.data,[
 [Date.parse('2026-10-28T00:00:00Z'),-40],
 [Date.parse('2026-10-28T00:15:00Z'),null],
 [Date.parse('2026-10-28T00:30:00Z'),null],
 [Date.parse('2026-10-28T00:45:00Z'),null],
]);
assert.equal(model.comparison.label,'7 days earlier');
assert.equal(model.comparison.start,week.selection.start);
assert.deepEqual(model.comparison.rows.map(r=>[r.sensor,r.count,r.latest,r.lastTime]),
 [[a,1,-40,'2026-10-21T00:02:00Z']]);
assert.equal(model.comparison.missing,1);
assert.equal(sensorChartModel(history,[a],'mean').comparison,null);
assert.equal(sensorChartModel(history,[a],'mean',{history:earlier(1),offsetDays:1})
 .comparison.label,'1 day earlier');
assert.deepEqual([...EARLIER_WINDOW_DAYS],[1,7,28]);
""",
    "earlier_window_must_match_the_loaded_window": """
for (const [window,offsetDays] of [
 [earlier(7),1],
 [earlier(3),3],
 [earlier(7,[],{measurement:'matric_temperature_c'}),7],
 [earlier(7,[],{stop:'2026-10-21T00:30:00Z'}),7],
 [{...earlier(7),intervalMilliseconds:5*60_000},7],
]) assert.throws(()=>sensorChartModel(history,[a],'mean',{history:window,offsetDays}),
 /earlier window/i);
""",
    "projection_merges_or_asks_for_a_repeat_read": """
const MINUTE=60_000;
const minutes=(seconds,extra={})=>({...input,intervalSeconds:seconds,...extra});
// One-minute intervals merge into 15 minutes, so the chart needs no read.
const merged=sensorChartProjection(minutes(60),null,15*MINUTE,[a],'mean');
assert.equal(merged.error,'');
assert.equal(merged.model.series[0].data[3][1],-10);
// A loaded 15-minute window cannot show 5 minutes. Null asks for a repeat read.
assert.equal(sensorChartProjection(minutes(900),null,5*MINUTE,[a],'mean'),null);
// The earlier window must also merge into the chart interval.
const week={history:minutes(900,{series:[],selection:{...selection,
 start:'2026-10-21T00:00:00Z',stop:'2026-10-21T01:00:00Z'}}),offsetDays:7};
assert.equal(sensorChartProjection(minutes(60),week,5*MINUTE,[a],'mean'),null);
assert.equal(sensorChartProjection(minutes(60),week,15*MINUTE,[a],'mean').error,'');
// A chart over the bucket bound keeps the loaded intervals and makes no read.
const month=minutes(3600,{selection:{...selection,stop:'2026-11-28T00:00:00Z'},
 series:Array.from({length:6},(_,i)=>series('sensor-'+i.toString(16).padStart(24,'0'),[]))});
assert.match(sensorChartProjection(month,null,5*MINUTE,[],'mean').error,/longer interval/);
// Other failures stay visible as errors.
assert.match(sensorChartProjection(minutes(60),null,15*MINUTE,[a,a],'mean').error,/sensor/i);
""",
    "map_clicks_open_markers_first_then_shaded_blocks": """
const {mapClickSensorFocus}=await import(
 pathToFileURL(process.cwd()+'/map/frontend/src/mapSensorPresentation.ts'));
const point=(sensor_name,influx_device_id,block_id)=>({type:'Feature',geometry:null,
 properties:{sensor_name,influx_device_id,block_id}});
const sensors=[point('Probe 1','SE0X','P'),point('Probe 2','SE0X','P'),point('Leaf','LW1','P'),
 point('Air','AIR',' B North '),point('Unlinked','','P')]
 .map(feature=>({enabled:true,feature}));
const [probe1,probe2,leaf,,unlinked]=sensors.map(({feature})=>feature);
const block=(boundary_name,boundary_type='vineyard_block')=>({type:'Feature',geometry:null,
 properties:{boundary_name,boundary_type}});
// One marker opens its device under the sensor name.
assert.deepEqual(mapClickSensorFocus([leaf],[],sensors,false),{title:'Leaf',devices:['LW1']});
// All markers at the click point count. A node and its probes share one device name.
assert.deepEqual(mapClickSensorFocus([probe1,probe2,leaf],[block('P')],sensors,true),
 {title:'3 sensors at this point',devices:['LW1','SE0X']});
// Only linked markers name the focus.
assert.deepEqual(mapClickSensorFocus([leaf,unlinked],[],sensors,false),{title:'Leaf',devices:['LW1']});
// A marker without a device name opens nothing, unless a shaded block is under it.
assert.equal(mapClickSensorFocus([unlinked],[block('P')],sensors,false),null);
assert.deepEqual(mapClickSensorFocus([unlinked],[block('P')],sensors,true),
 {title:'P sensors',devices:['LW1','SE0X']});
assert.deepEqual(mapClickSensorFocus([],[block(' B North ')],sensors,true),
 {title:'B North sensors',devices:['AIR']});
// Only a shaded vineyard block with named sensors opens history.
assert.equal(mapClickSensorFocus([],[block('P')],sensors,false),null);
assert.equal(mapClickSensorFocus([],[block('P','ranch')],sensors,true),null);
assert.equal(mapClickSensorFocus([],[block('Q')],sensors,true),null);
assert.equal(mapClickSensorFocus([],[block(' ')],sensors,true),null);
""",
}


@pytest.mark.parametrize("case", CASES)
def test_sensor_chart_projection_contract(case: str) -> None:
    """Use literal examples at the same projection interface as the rendered chart."""
    result = subprocess.run(
        ["node", "--input-type=module", "-e", SCRIPT.replace("CASE_BODY", CASES[case])],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr


def test_sensor_chart_csp_allows_only_the_approved_reading_origin() -> None:
    """Allow the existing anonymous API while retaining strict script and style policies."""
    source = (ROOT / "map/frontend/index.html").read_text()
    origins = set(re.search(r"connect-src ([^;\"]+)", source).group(1).split())
    assert origins == {
        "'self'",
        "https://tile.openstreetmap.org",
        "https://tile.opentopomap.org",
        "https://server.arcgisonline.com",
        "https://s3-west.nrp-nautilus.io",
        "https://nrp-thingsboard-influxdb.nrp-nautilus.io",
    }
    assert "script-src 'self';" in source
    assert "style-src 'self';" in source
