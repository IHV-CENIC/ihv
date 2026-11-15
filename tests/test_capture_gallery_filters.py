"""Exercise gallery filters through the shipped script and browser input events."""

from pathlib import Path
import subprocess


ROOT = Path(__file__).parents[1]


def test_gallery_filters_and_refresh() -> None:
    """Search, block and date controls compose and survive a changed manifest."""
    script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
class Element {
  constructor() {
    this.dataset = {}; this.children = []; this.value = ''; this.hidden = false;
    this.textContent = ''; this.listeners = {};
  }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  addEventListener(name, fn) { this.listeners[name] = fn; }
}
const ids = Object.fromEntries(
  ['source','state','gps','search','block','from','to','count','updated','empty'].map(
    id => [id, new Element()]));
const main = new Element();
const document = {
  getElementById: id => ids[id],
  createElement: () => new Element(),
  querySelector: () => main,
};
const row = (name, date, path, source = 'm3m') => ({
  name, date, path, source, state: 'sorted', gps_status: 'available', plotted_points: 1,
  image: 'images/' + 'a'.repeat(16) + '-' + 'b'.repeat(64) + '.png',
});
let manifest = {generated_at: '2026-11-14T00:00:00Z', sets: [
  row('north', '2026-07-24', 'IHV/SORTED/BLOCKS/B-North/2026-07-24/m3m/north'),
  row('combined', '2026-07-25', 'IHV/SORTED/BLOCKS/F+P/2026-07-25/i360/combined','i360'),
  row('south', '2026-07-26', 'IHV/SORTED/BLOCKS/B-South/2026-07-26/m3m/south'),
  row('unknown', 'Unknown', 'IHV_UPLOAD/_unsorted/I360/unknown','i360'),
  row('route', '2026-07-24', 'IHV/SORTED/UGCS/P/2026-07-24/m3m/route'),
]};
let interval;
const context = vm.createContext({document,
  fetch: async () => ({ok:true,json:async () => manifest}),
  setInterval: fn => { interval = fn; },
});
vm.runInContext(fs.readFileSync('map/frontend/public/sources/gallery.js','utf8'),context);
const refresh = async () => { await vm.runInContext('refresh()',context); };
const input = (id,value) => { ids[id].value = value; ids[id].listeners.input(); };
const count = expected => assert.equal(
  ids.count.textContent, `${expected} / ${manifest.sets.length} sets`);
const visibleDays = () => main.children.filter(day => !day.hidden);
(async () => {
  await refresh(); count(5);
  input('search','  B NORTH  '); count(1);
  input('search','north 2026-07-24'); count(1);
  input('search','not present'); count(0);
  assert.equal(visibleDays().length,0);
  assert.equal(ids.empty.hidden,false);
  input('search','');
  input('block','P'); count(1); // explicit composite, never UGCS/P
  input('source','m3m'); count(0);
  input('source','');
  input('from','2026-07-25'); input('to','2026-07-25'); count(1);
  input('block',''); count(1); // inclusive ends and unknown-date exclusion
  input('to','2026-07-24'); count(0); // reversed range fails closed
  input('from',''); input('to',''); count(5);
  input('block','B North'); count(1);
  manifest = {...manifest, generated_at:'2026-11-14T00:01:00Z', sets:[manifest.sets[1]]};
  await interval(); count(0);
  assert.equal(ids.block.value,'B North');
  assert.ok(ids.block.children.some(option => option.value === 'B North'));
  input('block',''); count(1);
  assert.equal(ids.empty.hidden,true);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, text=True, timeout=20
    )
    assert result.returncode == 0, result.stdout + result.stderr
