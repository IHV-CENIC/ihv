"""Let the pinned CVAT chart use a verified, externally managed backend claim."""

import argparse
from pathlib import Path


def patch_backend_storage(chart: Path) -> None:
    """Patch all backend mounts and omit PVC creation when an existing claim is set.

    Reject chart drift before writing any template.
    """
    root = chart / "templates" / "cvat_backend"
    old_claim = 'claimName: "{{ .Release.Name }}-backend-data"'
    new_claim = (
        "claimName: {{ .Values.cvat.backend.defaultStorage.existingClaim "
        '| default (printf "%s-backend-data" .Release.Name) | quote }}'
    )
    changes: dict[Path, str] = {}
    expected = {
        root / name / "deployment.yml"
        for name in (
            "server",
            "worker_annotation",
            "worker_chunks",
            "worker_export",
            "worker_import",
            "worker_utils",
        )
    }
    for path in sorted(root.rglob("deployment.yml")):
        text = path.read_text()
        if path in expected and text.count(old_claim) != 1:
            raise RuntimeError(f"Expected one backend claim reference in {path.name}.")
        if old_claim in text:
            changes[path] = text.replace(old_claim, new_claim)
    if set(changes) != expected:
        raise RuntimeError("Expected exactly the six pinned backend claim consumers.")
    storage = root / "storage.yml"
    text = storage.read_text()
    old_guard = "{{- if .Values.cvat.backend.defaultStorage.enabled }}"
    new_guard = (
        "{{- if and .Values.cvat.backend.defaultStorage.enabled "
        "(not .Values.cvat.backend.defaultStorage.existingClaim) }}"
    )
    if text.count(old_guard) != 1:
        raise RuntimeError("Expected one backend PVC creation condition.")
    changes[storage] = text.replace(old_guard, new_guard)

    # The pinned helper uses server settings for initializer resources. Preserve
    # those settings, but pass each caller's own mounts, including an empty list.
    old_initializer = 'include "cvat.backend.initContainers" . |'
    new_initializer = (
        'include "cvat.backend.initContainers" '
        '(dict "Values" .Values "additionalVolumeMounts" '
        "$localValues.additionalVolumeMounts) |"
    )
    initializer_callers = expected - {root / "worker_chunks" / "deployment.yml"}
    actual_callers = set()
    for path in sorted(root.rglob("*.yml")):
        text = changes.get(path, path.read_text())
        count = text.count(old_initializer)
        if path in initializer_callers and count != 1:
            raise RuntimeError(f"Expected one initializer call in {path.parent.name}.")
        if count:
            actual_callers.add(path)
            changes[path] = text.replace(old_initializer, new_initializer)
    if actual_callers != initializer_callers:
        raise RuntimeError("Expected exactly the five pinned initializer consumers.")
    helpers = chart / "templates" / "_helpers.tpl"
    text = helpers.read_text()
    old_mounts = (
        "concat .Values.cvat.backend.additionalVolumeMounts "
        "$localValues.additionalVolumeMounts"
    )
    header = '{{- define "cvat.backend.initContainers" -}}'
    if text.count(header) != 1:
        raise RuntimeError("Expected one initializer helper definition.")
    start = text.index(header)
    end = text.find("{{- define ", start + len(header))
    helper = text[start : end if end >= 0 else len(text)]
    if text.count(old_mounts) != 1 or helper.count(old_mounts) != 1:
        raise RuntimeError("Expected one initializer mount expression.")
    changes[helpers] = text.replace(
        old_mounts,
        "concat .Values.cvat.backend.additionalVolumeMounts .additionalVolumeMounts",
    )
    for path, text in changes.items():
        path.write_text(text)


def main() -> None:
    """Patch the temporary chart copy used by the maintained deployment script."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chart", type=Path)
    args = parser.parse_args()
    patch_backend_storage(args.chart)


if __name__ == "__main__":
    main()
