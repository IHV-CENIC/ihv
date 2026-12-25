"""Publish one checked pair. Run through publish_node_exclusions.sh in a clean snapshot."""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager, redirect_stdout
from io import StringIO
from pathlib import Path
import sys
import uuid

from common.io import kubectl
from common.io.cluster_access import AccessRequest, operator_access
from k8s.jobs import reader_pod
from k8s.nodes import registry_files

CLAIM = "ihv-node-exclusions"
OWNER = "app.kubernetes.io/managed-by"
MANAGER = "ihv-node-publisher"


def check_target(request: reader_pod.Request) -> None:
    """Require an existing dedicated claim and permission to clean up before starting."""

    client = operator_access()
    ns = request.namespace
    for check in (
        AccessRequest("get", "persistentvolumeclaims", ns, name=CLAIM),
        AccessRequest("create", "pods", ns),
        AccessRequest("get", "pods", ns, name=request.name),
        AccessRequest("create", "pods", ns, name=request.name, subresource="exec"),
        AccessRequest("delete", "pods", ns, name=request.name),
    ):
        if client.check(check) != "allowed":
            raise PermissionError(
                f"{ns}: cannot confirm {check.verb} {check.resource} {check.subresource}"
            )
    claim = kubectl.run_json(
        "get",
        "persistentvolumeclaims",
        CLAIM,
        "-o",
        "json",
        namespace=ns,
        request_timeout=20,
        timeout=30,
    )
    if (
        claim["metadata"].get("labels", {}).get(OWNER) != MANAGER
        or claim["spec"]["accessModes"] != ["ReadWriteMany"]
        or claim["spec"]["storageClassName"] != "rook-cephfs"
        or claim["status"]["phase"] != "Bound"
        or claim["metadata"].get("deletionTimestamp")
    ):
        raise ValueError(f"{ns}: require the dedicated bound registry claim")


@contextmanager
def writer(request: reader_pod.Request, out: Path) -> Iterator[None]:
    """Keep a bounded writer for staging and readback. Delete only its accepted UID."""

    try:
        if reader_pod.start(request, out, wait_seconds=180):
            raise RuntimeError(f"{request.namespace}: writer failed. Inspect {out}")
        yield
    finally:
        if (out / "created.json").is_file() and reader_pod.stop(
            request.namespace, request.name, out
        ):
            raise RuntimeError(f"{request.namespace}: cleanup unconfirmed. Inspect {out}")


def execute(request: reader_pod.Request, out: Path, program: str) -> str:
    """Stream the program and payload to the checked Pod. Keep them out of its spec."""

    code = (
        Path(registry_files.__file__).read_text() + "\nroot = Path('/workspace')\n" + program
    )
    buffer = StringIO()
    with redirect_stdout(buffer):
        result = reader_pod.run_script(
            request.namespace,
            request.name,
            code,
            [],
            out=out,
            interpreter="python3",
            timeout=45,
        )
    if result:
        raise RuntimeError(
            f"{request.namespace}: writer failed. Check both claims before retrying"
        )
    return buffer.getvalue().strip()


def publish(out: Path, namespaces: list[str]) -> None:
    """Verify both staged pairs before changing either pointer. Retain prior generations."""

    kubectl.enable_access()
    files = {name: (out / name).read_bytes() for name in registry_files.FILES}
    digest = registry_files.generation(files)
    profile = reader_pod.PROFILES["python"]
    image = reader_pod.pinned_image(profile, Path(profile.source).read_text())
    name = "ihv-node-publish-" + uuid.uuid4().hex[:12]
    writers = [
        reader_pod.Request(
            name,
            ns,
            "python",
            image,
            600,
            claim=CLAIM,
            writable=True,
            cpu="100m",
            memory="128Mi",
        )
        for ns in namespaces
    ]
    previous: dict[str, str | None] = {}
    for request in writers:
        check_target(request)
    with ExitStack() as stack:
        for request in writers:
            ns = request.namespace
            stack.enter_context(writer(request, out / ns))
            response = execute(
                request, out / ns, f"print(stage(root,{files!r}),current(root) or 'empty')"
            )
            staged, old = response.split()
            if staged != digest:
                raise ValueError(f"{ns}: staging verification failed")
            previous[ns] = None if old == "empty" else old
            (out / ns / "previous").write_text(old + "\n")
        for request in writers:
            ns = request.namespace
            result = execute(
                request,
                out / ns,
                f"activate(root,{digest!r},{previous[ns]!r})\nprint(current(root))",
            )
            if result != digest:
                raise ValueError(f"{ns}: verify both claims before retrying")
            (out / ns / "published").write_text(result + "\n")
            print(f"{ns}: verified {result}")


if __name__ == "__main__":
    publish(Path(sys.argv[1]), sys.argv[2:])
