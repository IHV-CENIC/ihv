"""Retain and validate exact-version readback checkpoint proofs."""

from contextlib import closing
import gzip
from io import BytesIO
import hashlib
import json
import re


from storage.recovery import report_readback_core as _core

CHECKPOINT_PREFIX = f"_backups/dagster-report-readback/v2/{_core.PARENT_SHA256}/"
MAX_PROOF_BYTES = 16 * 1024 * 1024
MAX_INFLATED_BYTES = 64 * 1024 * 1024
UID_PATTERN = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"


class ReadbackCheckpoint:
    """Retain and load exact-version proofs for one immutable captured inventory."""

    filenames = {"captured-versions.json.gz", "read-proof.jsonl.gz", "checkpoint.json"}

    def __init__(self, reader, publisher, uid, check_deadline):
        """Bind exact proof clients, a guarded Pod identity and retention deadline."""
        _core.demand(re.fullmatch(UID_PATTERN, uid), "Invalid checkpoint Pod UID")
        self.reader = reader
        self.publisher = publisher
        self.prefix = CHECKPOINT_PREFIX + uid + "/east/"
        self.check_deadline = check_deadline
        self.snapshot_ref = None
        self.current = None
        self.inventory_bytes = None
        self.last_snapshot_ref = None
        self.last_rows_ref = None
        self.last_token = None
        self.publication_failed = False

    def _read(self, reference, filename):
        """Read a bounded pinned proof and verify its identity, length and SHA-256."""
        _core.demand(isinstance(reference, dict), "Proof reference is invalid")
        _core.demand(
            set(reference) == {"key", "versionId", "bytes", "sha256"}, "Proof fields differ"
        )
        pattern = re.escape(CHECKPOINT_PREFIX) + UID_PATTERN + "/east/" + re.escape(filename)
        _core.demand(
            isinstance(reference["key"], str) and re.fullmatch(pattern, reference["key"]),
            "Proof key differs",
        )
        _core.demand(
            isinstance(reference["versionId"], str)
            and reference["versionId"] not in {"", "null"},
            "Proof version is invalid",
        )
        _core.demand(
            type(reference["bytes"]) is int and 0 <= reference["bytes"] <= MAX_PROOF_BYTES,
            "Proof size exceeds its bound",
        )
        _core.demand(
            isinstance(reference["sha256"], str)
            and re.fullmatch(r"[a-f0-9]{64}", reference["sha256"]),
            "Proof SHA-256 is invalid",
        )
        self.check_deadline()
        response = self.reader.get_object(
            Bucket=_core.BUCKET, Key=reference["key"], VersionId=reference["versionId"]
        )
        with closing(response["Body"]) as body:
            data = body.read(reference["bytes"] + 1)
        self.check_deadline()
        _core.demand(
            response.get("VersionId") == reference["versionId"]
            and response["ContentLength"] == len(data) == reference["bytes"],
            "Proof identity or length differs",
        )
        _core.demand(
            hashlib.sha256(data).hexdigest() == reference["sha256"], "Proof bytes differ"
        )
        return data

    def _publish(self, filename, data):
        """Publish one private auxiliary proof and verify its exact returned version."""
        self.check_deadline()
        _core.demand(
            filename in self.filenames and len(data) <= MAX_PROOF_BYTES,
            "Publication exceeds its bound",
        )
        self.publication_failed = True
        response = self.publisher.put_object(
            Bucket=_core.BUCKET, Key=self.prefix + filename, Body=data, ACL="private"
        )
        reference = {
            "key": self.prefix + filename,
            "versionId": response.get("VersionId"),
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
        print(json.dumps({"unverifiedCheckpointObject": reference}), flush=True)
        _core.demand(self._read(reference, filename) == data, "Checkpoint readback differs")
        self.publication_failed = False
        return reference

    @staticmethod
    def _inflate(data):
        """Inflate retained proof bytes within the fixed expanded-size limit."""
        with gzip.GzipFile(fileobj=BytesIO(data)) as stream:
            expanded = stream.read(MAX_INFLATED_BYTES + 1)
        _core.demand(len(expanded) <= MAX_INFLATED_BYTES, "Inflated proof exceeds its bound")
        return expanded

    def prepare(self, snapshots):
        """Retain immutable current and older version inventories for this session."""
        inventory_bytes = json.dumps(
            {key: snapshots[key] for key in ("current", "older")}, sort_keys=True
        ).encode()
        _core.demand(
            self.inventory_bytes is None or self.inventory_bytes == inventory_bytes,
            "Captured inventory changed",
        )
        self.inventory_bytes = inventory_bytes
        self.current = snapshots["current"]
        data = json.dumps(snapshots, sort_keys=True).encode()
        _core.demand(len(data) <= MAX_INFLATED_BYTES, "Snapshot exceeds its bound")
        self.snapshot_ref = self._publish(
            "captured-versions.json.gz", gzip.compress(data, mtime=0)
        )

    def load(self, token, names):
        """Verify a resume token and return captured versions and completed reads."""
        _core.demand(
            isinstance(token, dict) and set(token) == {"checkpointRef"},
            "Resume token is invalid",
        )
        saved = json.loads(self._read(token["checkpointRef"], "checkpoint.json"))
        _core.demand(
            saved["selectionSHA256"] == _core.PARENT_SHA256
            and saved["capturedNames"] == len(names),
            "Resume selection differs",
        )
        snapshots = json.loads(
            self._inflate(self._read(saved["snapshotRef"], "captured-versions.json.gz"))
        )
        current, older = snapshots["current"], snapshots["older"]
        _core.demand(
            set(current) == set(names) and set(older) <= set(names),
            "Resume inventory coverage differs",
        )
        for name, row in current.items():
            _core.demand(
                row["name"] == name
                and isinstance(row["versionId"], str)
                and row["versionId"] not in {"", "null"}
                and type(row["bytes"]) is int
                and row["bytes"] >= 0
                and isinstance(row["etag"], str)
                and isinstance(row["modified"], str),
                "Resume current version is invalid",
            )
        historical = snapshots["historical"]
        _core.demand(isinstance(historical, list), "Resume older sample is invalid")
        verified_historical = _core.validated_completed_reads(
            historical, _core.older_version_sample(older)
        )
        _core.demand(len(verified_historical) <= 10, "Resume older sample differs")
        body = self._inflate(self._read(saved["rowsRef"], "read-proof.jsonl.gz"))
        _core.demand(not body or body.endswith(b"\n"), "Resume rows are incomplete")
        completed = _core.validated_completed_reads(
            [json.loads(line) for line in body.splitlines()], current
        )
        _core.demand(
            len(completed) == saved["reportsRead"]
            and sum(r["bytes"] for r in completed.values()) == saved["bytesRead"],
            "Resume totals differ",
        )
        _core.demand(
            type(saved["reportsRead"]) is int
            and type(saved["bytesRead"]) is int
            and type(saved["complete"]) is bool,
            "Resume totals are invalid",
        )
        _core.demand(
            saved["complete"] == (len(completed) == len(names)), "Resume completion differs"
        )
        _core.demand(
            saved["rowsRef"]["key"].rsplit("/", 1)[0]
            == token["checkpointRef"]["key"].rsplit("/", 1)[0],
            "Resume owner differs",
        )
        _core.demand(
            not completed or len(verified_historical) == 10,
            "Current reads precede the complete older sample",
        )
        self.inventory_bytes = json.dumps(
            {key: snapshots[key] for key in ("current", "older")}, sort_keys=True
        ).encode()
        self.snapshot_ref = saved["snapshotRef"]
        self.current = current
        return snapshots, list(completed.values())

    def save(self, path, names):
        """Retain verified completed rows and return their read-back checkpoint token."""
        _core.demand(self.snapshot_ref is not None, "Captured inventory is not retained")
        raw = path.read_bytes()
        _core.demand(
            len(raw) <= MAX_INFLATED_BYTES and (not raw or raw.endswith(b"\n")),
            "Checkpoint rows are incomplete",
        )
        data = gzip.compress(raw, mtime=0)
        if (
            self.last_rows_ref
            and hashlib.sha256(data).hexdigest() == self.last_rows_ref["sha256"]
            and self.snapshot_ref == self.last_snapshot_ref
        ):
            return self.last_token
        _core.demand(
            self.current is not None and set(self.current) == set(names),
            "Checkpoint selection differs",
        )
        rows = list(
            _core.validated_completed_reads(
                [json.loads(line) for line in raw.splitlines()], self.current
            ).values()
        )
        state = {
            "selectionSHA256": _core.PARENT_SHA256,
            "capturedNames": len(names),
            "reportsRead": len(rows),
            "bytesRead": sum(r["bytes"] for r in rows),
            "complete": len(rows) == len(names),
            "snapshotRef": self.snapshot_ref,
            "rowsRef": self._publish("read-proof.jsonl.gz", data),
        }
        reference = self._publish(
            "checkpoint.json", (json.dumps(state, sort_keys=True) + "\n").encode()
        )
        self.last_rows_ref = state["rowsRef"]
        self.last_snapshot_ref = self.snapshot_ref
        self.last_token = {"checkpointRef": reference}
        print(
            json.dumps(
                {
                    "verifiedReadbackCheckpoint": {
                        "reportsRead": len(rows),
                        "bytesRead": state["bytesRead"],
                        "complete": state["complete"],
                        "resumeToken": self.last_token,
                    }
                }
            ),
            flush=True,
        )
        return self.last_token
