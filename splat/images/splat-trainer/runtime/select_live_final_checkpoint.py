"""Select the final checkpoint and clear the earlier resume step for evaluation."""

import argparse
import hashlib
import json
import re
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("config", type=Path)
p.add_argument("final_step", type=int)
p.add_argument("total_steps", type=int)
a = p.parse_args()
assert a.final_step == a.total_steps - 1 and a.total_steps > 0
source = a.config.read_text()
assert re.search(r"^max_num_iterations: " + str(a.total_steps) + r"$", source, re.M)
pattern = r"^load_step: (?:None|null|[0-9]+)$"
assert len(re.findall(pattern, source, re.M)) == 1
changed = re.sub(pattern, "load_step: " + str(a.final_step), source, flags=re.M)
backup = a.config.with_name("config-resume-input.yml")
if changed != source:
    if not backup.exists():
        backup.write_text(source)
    a.config.write_text(changed)
proof = {
    "status": "later_eval_export_select_exact_target_checkpoint",
    "config": str(a.config),
    "old_sha256": hashlib.sha256(source.encode()).hexdigest(),
    "new_sha256": hashlib.sha256(changed.encode()).hexdigest(),
    "selected_final_step": a.final_step,
    "running_optimizer_state_modified": False,
}
print(json.dumps(proof), flush=True)
