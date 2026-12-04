"""Exercise map sensor marker colors through the public overlay projection and layer spec."""

from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).parents[2]
SCRIPT = r"""
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const src = (name) => pathToFileURL(process.cwd() + '/map/frontend/src/' + name);
const {NO_READING_COLOR, sensorOverlayFeatures, sensorOverlayModel} =
 await import(src('sensorOverlay.ts'));
const {sensorLayers} = await import(src('mapReferenceLayers.ts'));
const {expression} = await import(pathToFileURL(process.cwd() +
 '/map/frontend/node_modules/@maplibre/maplibre-gl-style-spec/dist/index.mjs'));
const a='sensor-0123456789abcdef01234567';
const b='sensor-1123456789abcdef01234567';
const c='sensor-2123456789abcdef01234567';
const d='sensor-3123456789abcdef01234567';
const e='sensor-4123456789abcdef01234567';
// The public sensor list: two inventory devices share the name SDI-6.
const identity=(device_name)=>({device_name,block:null,label:null});
const identities=new Map([[a,identity('D1')],[b,identity('D2')],[c,identity('D3')],
 [d,identity('SDI-6')],[e,identity('SDI-6')]]);
const selection={measurement:'matric_potential_kpa',
 start:'2026-12-03T20:00:00Z',stop:'2026-12-04T20:00:00Z'};
// One validated reading of the selected measurement for an alias and its inventory device.
const row=(sensor,time,value)=>({sensor,...identities.get(sensor),
 measurement:selection.measurement,time,value});
const history=(readings,nextOffset=null)=>({selection,readings,pages:1,nextOffset,
 fetchedAt:'2026-12-04T20:00:05Z'});
const readings=[
 row(a,'2026-12-04T01:00:00Z',10),
 row(a,'2026-12-04T03:00:00.5Z',30),
 row(a,'2026-12-04T02:00:00Z',20),
 row(b,'2026-12-04T01:00:00Z',0),
 row(c,'2026-12-04T01:00:00Z',3.75),
];
const model=(rows,statistic,devices)=>sensorOverlayModel(history(rows),statistic,devices,
 identities);
CASE_BODY
"""
CASES = {
    "statistics_follow_each_device": """
const values=(statistic)=>Object.fromEntries([...model(readings,statistic,['D1','D2','D3'])
 .devices].map(([name,item])=>[name,item.value]));
assert.deepEqual(values('latest'),{D1:30,D2:0,D3:3.75});
assert.deepEqual(values('mean'),{D1:20,D2:0,D3:3.75});
assert.deepEqual(values('min'),{D1:10,D2:0,D3:3.75});
assert.deepEqual(values('max'),{D1:30,D2:0,D3:3.75});
assert.equal(model(readings,'latest',['D1']).measurement.unit,'kPa');
""",
    "colors_scale_between_the_shown_extremes": """
const shown=model(readings,'latest',['D1','D2','D3']);
assert.deepEqual(shown.domain,{min:0,max:30});
assert.equal(shown.devices.get('D2').color,'#440154');
assert.equal(shown.devices.get('D1').color,'#fde725');
// 3.75 of 30 sits halfway between the first two of five evenly spaced stops.
assert.equal(shown.devices.get('D3').color,'#402a70');
assert.deepEqual(shown.legend,[
 {value:0,color:'#440154'},{value:7.5,color:'#3b528b'},{value:15,color:'#21918c'},
 {value:22.5,color:'#5ec962'},{value:30,color:'#fde725'}]);
""",
    "one_value_uses_the_middle_color": """
const shown=model([row(b,'2026-12-04T01:00:00Z',-12)],'mean',['D2']);
assert.deepEqual(shown.domain,{min:-12,max:-12});
assert.equal(shown.devices.get('D2').color,'#21918c');
assert.deepEqual(shown.legend,[{value:-12,color:'#21918c'}]);
""",
    "names_without_one_device_stay_uncolored": """
// Only one SDI-6 device reports, but its reading can belong to either marker device.
const shown=model([...readings,row(d,'2026-12-04T01:00:00Z',500),
 {...row(c,'2026-12-04T01:00:00Z',-500),device_name:null}],'latest',
 ['D1','D2','D3','D4','SDI-6']);
assert.deepEqual([...shown.devices.keys()].sort(),['D1','D2','D3']);
assert.deepEqual(shown.missing,['D4']);
assert.deepEqual(shown.ambiguous,['SDI-6']);
assert.deepEqual(shown.domain,{min:0,max:30});
// A node and its probes are markers with one device name, so they share its color.
const probes=model(readings,'latest',['D1','D2','D2']);
assert.deepEqual(probes.ambiguous,[]);
assert.deepEqual([...probes.devices.keys()].sort(),['D1','D2']);
const empty=model([],'latest',['D1']);
assert.equal(empty.domain,null);
assert.deepEqual(empty.legend,[]);
assert.deepEqual(empty.missing,['D1']);
""",
    "partial_history_rejects": """
// The API returns the oldest readings first, so a partial window has no recent readings.
assert.throws(()=>sensorOverlayModel(history(readings,20000),'latest',['D1'],identities),
 /more readings/);
""",
    "invalid_selections_reject": """
assert.throws(()=>sensorOverlayModel({...history(readings),
 selection:{...selection,measurement:'temperature'}},'latest',['D1'],identities),/unit/i);
assert.throws(()=>model(readings,'median',['D1']),/statistic/i);
""",
    "features_carry_marker_colors": """
const feature=(id,extra={})=>({type:'Feature',geometry:{type:'Point',coordinates:[0,0]},
 properties:{influx_device_id:id,label:id,...extra}});
const input=[feature('D1'),feature('D4'),feature(''),{...feature('D2'),properties:null}];
assert.equal(sensorOverlayFeatures(input,null),input);
const output=sensorOverlayFeatures(input,model(readings,'latest',['D1','D2','D4']));
assert.deepEqual(output.map(f=>f.properties?.overlay_color),
 ['#fde725',NO_READING_COLOR,NO_READING_COLOR,NO_READING_COLOR]);
assert.equal(output[0].properties.label,'D1');
assert.equal(input[0].properties.overlay_color,undefined);
""",
    "marker_layer_uses_overlay_colors": """
const [points]=sensorLayers();
const color=expression.createExpression(points.paint['circle-color'],{type:'color'});
assert.equal(color.result,'success');
const paint=(properties)=>String(color.value.evaluate({zoom:16},{properties}));
assert.equal(paint({overlay_color:'#402a70'}),'#402a70');
// A marker without an overlay color keeps the normal marker color.
assert.equal(paint({label:'D1'}),'#f6c453');
""",
}


@pytest.mark.parametrize("case", CASES)
def test_sensor_overlay_contract(case: str) -> None:
    """Use literal examples at the same interface the map controls and layers use."""
    result = subprocess.run(
        ["node", "--input-type=module", "-e", SCRIPT.replace("CASE_BODY", CASES[case])],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
