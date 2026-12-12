"""Exercise map sensor marker colors through the public overlay projection and layer spec."""

from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).parents[3]
SCRIPT = r"""
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const src = (name) => pathToFileURL(process.cwd() + '/map/frontend/src/' + name);
const {NO_READING_COLOR, sensorOverlayBasemapSaturation, sensorOverlayBlocks,
 sensorOverlayBoundaries, sensorOverlayDeviceValue, sensorOverlayFeatures,
 sensorOverlayModel} = await import(src('sensorOverlay.ts'));
const {boundaryLayers, sensorLayers} = await import(src('mapReferenceLayers.ts'));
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
// One loaded hour with one reading at the given source time.
const one=(start,value,time=start)=>({start,count:1,mean:value,min:value,max:value,
 firstTime:time,lastTime:time,lastValue:value});
// The loaded hours of an alias with the inventory fields of its sensor list entry.
const series=(sensor,buckets)=>({sensor,...(identities.get(sensor)??identity(null)),buckets});
const history=(items)=>({selection,intervalSeconds:3600,series:items,
 fetchedAt:'2026-12-04T20:00:05Z'});
const loaded=[
 series(a,[one('2026-12-04T01:00:00Z',10),one('2026-12-04T02:00:00Z',20),
  one('2026-12-04T03:00:00Z',30,'2026-12-04T03:00:00.5Z')]),
 series(b,[one('2026-12-04T01:00:00Z',0)]),
 series(c,[one('2026-12-04T01:00:00Z',3.75)]),
];
const model=(items,statistic,devices)=>sensorOverlayModel(history(items),statistic,devices,
 identities);
CASE_BODY
"""
CASES = {
    "statistics_follow_each_device": """
const values=(statistic)=>Object.fromEntries([...model(loaded,statistic,['D1','D2','D3'])
 .devices].map(([name,item])=>[name,item.value]));
assert.deepEqual(values('latest'),{D1:30,D2:0,D3:3.75});
assert.deepEqual(values('mean'),{D1:20,D2:0,D3:3.75});
assert.deepEqual(values('min'),{D1:10,D2:0,D3:3.75});
assert.deepEqual(values('max'),{D1:30,D2:0,D3:3.75});
assert.equal(model(loaded,'latest',['D1']).measurement.unit,'kPa');
""",
    "statistics_merge_the_loaded_intervals": """
// Three readings in the first hour and one in the last. The mean weights each hour by its
// count.
const hours=[series(a,[
 {...one('2026-12-04T01:00:00Z',10),count:3,min:5,max:15,lastValue:12,
  lastTime:'2026-12-04T01:59:00Z'},
 one('2026-12-04T05:00:00Z',30,'2026-12-04T05:10:00Z')])];
const value=(statistic)=>model(hours,statistic,['D1']).devices.get('D1').value;
assert.equal(value('mean'),15);
assert.equal(value('min'),5);
assert.equal(value('max'),30);
assert.equal(value('latest'),30);
""",
    "colors_scale_between_the_shown_extremes": """
const shown=model(loaded,'latest',['D1','D2','D3']);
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
const shown=model([series(b,[one('2026-12-04T01:00:00Z',-12)])],'mean',['D2']);
assert.deepEqual(shown.domain,{min:-12,max:-12});
assert.equal(shown.devices.get('D2').color,'#21918c');
assert.deepEqual(shown.legend,[{value:-12,color:'#21918c'}]);
""",
    "names_without_one_device_stay_uncolored": """
// Only one SDI-6 device reports, but its reading can belong to either marker device.
// The last alias is not in the sensor list, so it has no device name.
const shown=model([...loaded,series(d,[one('2026-12-04T01:00:00Z',500)]),
 series('sensor-5123456789abcdef01234567',[one('2026-12-04T01:00:00Z',-500)])],'latest',
 ['D1','D2','D3','D4','SDI-6']);
assert.deepEqual([...shown.devices.keys()].sort(),['D1','D2','D3']);
assert.deepEqual(shown.missing,['D4']);
assert.deepEqual(shown.ambiguous,['SDI-6']);
assert.deepEqual(shown.domain,{min:0,max:30});
// A node and its probes are markers with one device name, so they share its color.
const probes=model(loaded,'latest',['D1','D2','D2']);
assert.deepEqual(probes.ambiguous,[]);
assert.deepEqual([...probes.devices.keys()].sort(),['D1','D2']);
const empty=model([],'latest',['D1']);
assert.equal(empty.domain,null);
assert.deepEqual(empty.legend,[]);
assert.deepEqual(empty.missing,['D1']);
""",
    "chart_rows_show_the_map_value_of_their_device": """
// D3 reads but has no map marker, D4 is a map device without a reading, and SDI-6 is shared.
const shown=model([...loaded,series(d,[one('2026-12-04T01:00:00Z',500)])],'latest',
 ['D1','D2','D4','SDI-6']);
assert.deepEqual(sensorOverlayDeviceValue(shown,'D1'),
 {text:'30 kPa',color:shown.devices.get('D1').color});
assert.deepEqual(sensorOverlayDeviceValue(shown,'D4'),
 {text:'No reading',color:NO_READING_COLOR});
assert.deepEqual(sensorOverlayDeviceValue(shown,'SDI-6'),
 {text:'Shared name',color:NO_READING_COLOR});
// A device without a map marker, or an alias without a device, has no map color.
assert.deepEqual(sensorOverlayDeviceValue(shown,'D3'),{text:'Not on the map',color:null});
assert.deepEqual(sensorOverlayDeviceValue(shown,null),{text:'Not on the map',color:null});
""",
    "invalid_selections_reject": """
assert.throws(()=>sensorOverlayModel({...history(loaded),
 selection:{...selection,measurement:'temperature'}},'latest',['D1'],identities),/unit/i);
assert.throws(()=>model(loaded,'median',['D1']),/statistic/i);
""",
    "features_carry_marker_colors": """
const feature=(id,extra={})=>({type:'Feature',geometry:{type:'Point',coordinates:[0,0]},
 properties:{influx_device_id:id,label:id,...extra}});
const input=[feature('D1'),feature('D4'),feature(''),{...feature('D2'),properties:null}];
assert.equal(sensorOverlayFeatures(input,null),input);
const output=sensorOverlayFeatures(input,model(loaded,'latest',['D1','D2','D4']));
assert.deepEqual(output.map(f=>f.properties?.overlay_color),
 ['#fde725',NO_READING_COLOR,NO_READING_COLOR,NO_READING_COLOR]);
assert.equal(output[0].properties.label,'D1');
assert.equal(input[0].properties.overlay_color,undefined);
""",
    "blocks_average_their_devices": """
const sensor=(id,block_id)=>({type:'Feature',geometry:{type:'Point',coordinates:[0,0]},
 properties:{influx_device_id:id,block_id}});
// D1 has a node and a probe marker in block P. Each device counts once in its block mean.
const sensors=[sensor('D1','P'),sensor('D1','P'),sensor('D2','P'),sensor('D3','F'),
 sensor('D4','F'),sensor('D5',''),sensor('D6','Office')];
const shown=model(loaded,'latest',['D1','D2','D3','D4','D5']);
const blocks=sensorOverlayBlocks(shown,sensors);
// F has a reporting device and a device without readings, so its summary covers 1 of 2.
assert.deepEqual(Object.fromEntries(blocks),{
 P:{value:15,color:'#21918c',devices:2,total:2},
 F:{value:3.75,color:'#402a70',devices:1,total:2}});
// Minimum and maximum keep the block extreme, so a cold device is not averaged away.
const lowest=sensorOverlayBlocks(model(loaded,'min',['D1','D2','D3']),sensors);
assert.deepEqual(Object.fromEntries([...lowest].map(([block,item])=>[block,item.value])),
 {P:0,F:3.75});
const highest=sensorOverlayBlocks(model(loaded,'max',['D1','D2','D3']),sensors);
assert.deepEqual(Object.fromEntries([...highest].map(([block,item])=>[block,item.value])),
 {P:30,F:3.75});
assert.equal(sensorOverlayBlocks(model([],'latest',['D1']),sensors).size,0);
""",
    "blocks_shade_vineyard_boundaries": """
const boundary=(boundary_name,boundary_type='vineyard_block')=>({type:'Feature',geometry:null,
 properties:{boundary_name,boundary_type,display_color:'#123456',display_fill_opacity:0.5}});
const input=[boundary('P'),boundary('C1'),
 boundary('Big 1/Still boundary','ugcs_route_boundary')];
assert.equal(sensorOverlayBoundaries(input,null),input);
const blocks=new Map([['P',{value:15,color:'#21918c',devices:2,total:2}]]);
const output=sensorOverlayBoundaries(input,blocks);
assert.equal(output[0].properties.overlay_color,'#21918c');
assert.equal(output[0].properties.display_fill_opacity,0.5);
// A block without readings fades, so it does not read as a value on the scale.
assert.equal(output[1].properties.overlay_color,NO_READING_COLOR);
assert.ok(output[1].properties.display_fill_opacity<input[1].properties.display_fill_opacity);
assert.equal(output[2],input[2]);
assert.equal(input[0].properties.overlay_color,undefined);
const [fill]=boundaryLayers().filter(layer=>layer.id==='ihv-boundary-fill');
const color=expression.createExpression(fill.paint['fill-color'],{type:'color'});
const paint=(properties)=>String(color.value.evaluate({zoom:16},{properties}));
assert.equal(paint({display_color:'#123456',overlay_color:'#21918c'}),'#21918c');
assert.equal(paint({display_color:'#123456'}),'#123456');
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
    "colored_markers_draw_above_gray_markers": """
// Live SDI-12 nodes share a position with a later SE01 marker, which hid their color.
const [points]=sensorLayers();
const key=expression.createExpression(points.layout?.['circle-sort-key'],{type:'number'});
assert.equal(key.result,'success');
const rank=(properties)=>key.value.evaluate({zoom:16},{properties});
assert.ok(rank({overlay_color:'#fde725'})>rank({overlay_color:NO_READING_COLOR}));
// Without a reading or an overlay, markers keep their source order.
assert.equal(rank({overlay_color:NO_READING_COLOR}),rank({label:'D1'}));
""",
    "charted_markers_have_a_ring_in_the_chart_color": """
// The history chart marks its sensors on the map with a ring in each chart line color.
const [points]=sensorLayers();
const evaluate=(property,type,properties)=>{
 const compiled=expression.createExpression(points.paint[property],{type});
 assert.equal(compiled.result,'success');
 return compiled.value.evaluate({zoom:16},{properties});};
assert.equal(String(evaluate('circle-stroke-color','color',{chart_color:'#e15759'})),'#e15759');
assert.equal(String(evaluate('circle-stroke-color','color',{label:'D1'})),'#10231f');
assert.ok(evaluate('circle-stroke-width','number',{chart_color:'#e15759'})>
 evaluate('circle-stroke-width','number',{label:'D1'}));
assert.ok(evaluate('circle-radius','number',{chart_color:'#e15759'})>
 evaluate('circle-radius','number',{label:'D1'}));
// A charted marker draws above a colored marker at the same position.
const key=expression.createExpression(points.layout?.['circle-sort-key'],{type:'number'});
const rank=(properties)=>key.value.evaluate({zoom:16},{properties});
assert.ok(rank({chart_color:'#e15759',overlay_color:NO_READING_COLOR})>
 rank({overlay_color:'#fde725'}));
assert.ok(rank({chart_color:'#e15759'})>rank({label:'D1'}));
""",
    "basemap_turns_gray_under_an_overlay": """
// The raster basemap draws vineyard land use green, which can read as a scale color.
const {basemapStyle,BASEMAP_LAYER_ID}=await import(src('mapBasemap.ts'));
const {validateStyleMin}=await import(pathToFileURL(process.cwd() +
 '/map/frontend/node_modules/@maplibre/maplibre-gl-style-spec/dist/index.mjs'));
const styled=(saturation)=>{const style=basemapStyle('street');
 style.layers=style.layers.map(layer=>layer.id===BASEMAP_LAYER_ID?
  {...layer,paint:{'raster-saturation':saturation}}:layer);return style;};
const shown=sensorOverlayBasemapSaturation(model(loaded,'latest',['D1']));
assert.equal(shown,-1);
assert.deepEqual(validateStyleMin(styled(shown)),[]);
// Without an overlay, the basemap keeps its own colors.
assert.equal(sensorOverlayBasemapSaturation(null),0);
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
