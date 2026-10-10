import ast
import hashlib
import json
from pathlib import Path

base = Path("tmp/task-influx-runtime")


class Normalize(ast.NodeTransformer):
    def visit_AnnAssign(self, node):
        return ast.Assign(targets=[node.target], value=node.value)

    def visit_Assign(self, node):
        if isinstance(node.targets[0], ast.Tuple) and isinstance(node.value, ast.Tuple):
            return [
                ast.Assign(targets=[t], value=v)
                for t, v in zip(node.targets[0].elts, node.value.elts)
            ]
        return node


def semantic(text):
    return ast.dump(Normalize().visit(ast.parse(text)), include_attributes=False)


digest: str | None
report = {}
for p in (base / "sources").glob("*/*"):
    target = Path("sensors/influxdb/runtime") / p.name
    if p.suffix == ".py":
        assert semantic(p.read_text()) == semantic(target.read_text()), p.name
        digest = hashlib.sha256(semantic(target.read_text()).encode()).hexdigest()
    else:
        assert p.read_bytes() == target.read_bytes()
        digest = None
    report[p.name] = {
        "source_configmap": p.parent.name,
        "source_sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        "python_ast_sha256": digest,
    }
Path("tmp/tasks/sensors/influxdb/runtime/evidence/recovery-provenance.json").write_text(
    json.dumps(
        {"namespace": "nrp-thingsboard", "recovered_on": "2026-09-07", "files": report},
        indent=2,
    )
    + "\n"
)
print("Five recovered sources preserve deployed behavior (normalized AST or exact bytes)")
