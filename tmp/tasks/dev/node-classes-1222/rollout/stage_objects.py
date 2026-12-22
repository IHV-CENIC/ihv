"""Write the list-changed objects of some kinds from the repo manifests to one stage file.

Usage: python stage_objects.py OBJECTS_TSV MANIFEST_LIST KINDS OUT_YAML [NS/NAME=FIELD:VALUE]
KINDS is a comma-separated list. Each NS/NAME=FIELD:VALUE keeps a live value that differs
from the repo, such as ihv-cenic/ihv-data-mirror-pacific=spec.suspend:false, so the apply
changes only the node lists.
"""

import json
import sys
from pathlib import Path

import yaml

objects_tsv, manifest_list, kinds, out = sys.argv[1:5]
keep = {}
for item in sys.argv[5:]:
    target, _, setting = item.partition("=")
    field, _, value = setting.partition(":")
    keep.setdefault(target, []).append((field.split("."), json.loads(value)))
wanted = set()
for line in Path(objects_tsv).read_text().splitlines():
    kind, ref, lists, other, _ = line.split("\t")
    if kind in kinds.split(",") and lists != "lists=0":
        wanted.add((kind, ref))
docs = []
for name in Path(manifest_list).read_text().split():
    loaded = [doc for doc in yaml.safe_load_all(Path(name).read_text()) if doc]
    expanded = []
    for doc in loaded:
        expanded += doc["items"] if doc.get("kind") == "List" else [doc]
    for doc in expanded:
        if not doc or "kind" not in doc or "name" not in doc.get("metadata", {}):
            continue
        meta = doc["metadata"]
        ref = f"{meta.get('namespace', 'ihv-cenic')}/{meta['name']}"
        if (doc["kind"], ref) not in wanted:
            continue
        meta.setdefault("namespace", ref.split("/")[0])
        for path, value in keep.get(ref, []):
            node = doc
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = value
        docs.append(doc)
        wanted.discard((doc["kind"], ref))
Path(out).write_text(yaml.safe_dump_all(docs, sort_keys=False))
print(f"{len(docs)} objects written, {len(wanted)} not found: {sorted(wanted)}")
