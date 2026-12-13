"""Coordinate bounded full and resumable report readback workers."""

from contextlib import closing
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import re


from storage.recovery.mirror import report_readback_core as _core
from storage.recovery.mirror.report_readback_budget import ReadbackBudget
from storage.recovery.mirror import report_readback_checkpoint as _checkpoint
from storage.recovery.s3_exact_version import is_stored_version


def resumable_main():
    """Resume frozen East versions and retain completed reads before a terminal failure."""
    uid = os.environ["READBACK_POD_UID"]
    output = Path(os.environ["READBACK_OUTPUT"])
    output.mkdir(parents=True, exist_ok=True)
    budget = ReadbackBudget(seconds=10200, retention_seconds=120)

    transport = _core.RegionalTransport()
    _core.demand(re.fullmatch(_checkpoint.UID_PATTERN, uid), "Invalid Pod UID")
    prefix = _checkpoint.CHECKPOINT_PREFIX + uid + "/east/"
    keys = {prefix + filename for filename in _checkpoint.ReadbackCheckpoint.filenames}
    with (
        closing(_core.make_client("east", transport)) as reader,
        closing(_core.make_client("east", transport, publication_keys=keys)) as publisher,
    ):
        with closing(_core.make_client("west", transport)) as negative:
            try:
                negative.get_object(Bucket=_core.BUCKET, Key=_core.PARENT_KEY)
            except _core.ReadbackGuard:
                pass
            else:
                raise _core.ReadbackGuard("West negative control unexpectedly succeeded")
        _core.demand(
            transport.blocked == 1 and transport.allowed == 0, "West control is not blocked"
        )
        _core.demand(
            reader.get_bucket_versioning(Bucket=_core.BUCKET).get("Status") == "Enabled",
            "Versioning is disabled",
        )
        response = reader.get_object(Bucket=_core.BUCKET, Key=_core.PARENT_KEY)
        with closing(response["Body"]) as body:
            retained = body.read(_checkpoint.MAX_PROOF_BYTES + 1)
        _core.demand(len(retained) == response["ContentLength"], "Retained list is incomplete")
        names = _core.selection(retained)
        session = _checkpoint.ReadbackCheckpoint(
            reader, publisher, uid, budget.check_retention_deadline
        )
        resume = os.environ.get("READBACK_RESUME", "")
        if resume:
            snapshots, prior = session.load(json.loads(resume), names)
        else:
            current, older = _core.inventory(reader, names, budget.check_data_deadline)
            snapshots = {"current": current, "older": older, "historical": []}
            prior = []
            session.prepare(snapshots)
        proof = output / "read-proof.jsonl"
        proof.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in prior))
        session.save(proof, names)
        try:
            completed_historical = _core.validated_completed_reads(
                snapshots["historical"], _core.older_version_sample(snapshots["older"])
            )
            for name, row in _core.older_version_sample(snapshots["older"]).items():
                if name in completed_historical:
                    continue
                snapshots["historical"].append(
                    _core.read_version(
                        reader, row, budget.check_data_deadline, budget.throttle
                    )
                )
                session.prepare(snapshots)
                session.save(proof, names)
            total = _core.read_current_set(
                reader,
                names,
                snapshots["current"],
                proof,
                budget.check_data_deadline,
                budget.throttle,
                budget.stop.set,
                resumed=prior,
                checkpoint=lambda path: session.save(path, names),
            )
        except BaseException:
            if not session.publication_failed:
                try:
                    session.save(proof, names)
                except BaseException as error:
                    print(
                        json.dumps(
                            {
                                "finalCheckpointFailed": type(error).__name__,
                                "existingResumeToken": session.last_token,
                            }
                        ),
                        flush=True,
                    )
            raise
        _core.demand(
            total == sum(r["bytes"] for r in snapshots["current"].values()),
            "Complete byte total differs",
        )
        token = session.save(proof, names)
        print(
            json.dumps(
                {
                    "complete": True,
                    "mode": "resumable",
                    "reportsRead": len(names),
                    "bytesRead": total,
                    "capturedNames": len(names),
                    "resumedReports": len(prior),
                    "selectionSHA256": _core.PARENT_SHA256,
                    "olderVersionReads": snapshots["historical"],
                    "naturalOlderNames": len(snapshots["older"]),
                    "blockedWestRequests": transport.blocked,
                    "proofReadbackPassed": True,
                    "atomicSnapshot": False,
                    "currentWestParity": False,
                    "wholeMigrationComplete": False,
                    "resumeToken": token,
                }
            ),
            flush=True,
        )


def main():
    """Run preflight or complete readback, then read back only owned proof objects."""
    os.umask(0o077)
    mode = os.environ["READBACK_MODE"]
    _core.demand(mode in {"preflight", "full", "resumable"}, "Unknown readback mode")
    if mode == "resumable":
        return resumable_main()
    uid = os.environ["READBACK_POD_UID"]
    _core.demand(
        re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", uid), "Invalid Pod UID"
    )
    output = Path(os.environ["READBACK_OUTPUT"])
    output.mkdir(parents=True, exist_ok=True)
    budget = ReadbackBudget(seconds=240 if mode == "preflight" else 10200)

    transport = _core.RegionalTransport()
    evidence = f"_backups/dagster-report-readback/v1/{_core.PARENT_SHA256}/{uid}/east/"
    proof_names = ["captured-versions.json.gz", "read-proof.jsonl.gz", "completion.json"]
    result = {
        "complete": False,
        "mode": mode,
        "podUID": uid,
        "selectionSHA256": _core.PARENT_SHA256,
    }
    with closing(_core.make_client("east", transport)) as reader:
        try:
            with closing(_core.make_client("west", transport)) as negative:
                try:
                    negative.get_object(Bucket=_core.BUCKET, Key=_core.PARENT_KEY)
                except _core.ReadbackGuard:
                    pass
                else:
                    raise _core.ReadbackGuard("West negative control unexpectedly succeeded")
            _core.demand(
                transport.blocked == 1 and transport.allowed == 0,
                "West control is not blocked",
            )
            _core.demand(
                reader.get_bucket_versioning(Bucket=_core.BUCKET).get("Status") == "Enabled",
                "Versioning is disabled",
            )
            response = reader.get_object(Bucket=_core.BUCKET, Key=_core.PARENT_KEY)
            with closing(response["Body"]) as body:
                retained = body.read(16 * 1024 * 1024 + 1)
            _core.demand(
                len(retained) == response["ContentLength"], "Retained list is incomplete"
            )
            names = _core.selection(retained)
            current, older = _core.inventory(reader, names, budget.check_data_deadline)
            snapshots = {"current": current, "older": older}
            with gzip.open(output / proof_names[0], "wt", encoding="utf-8") as file:
                json.dump(snapshots, file, sort_keys=True)
            eligible = sorted(
                name
                for name, rows in older.items()
                if any(0 < row["bytes"] <= _core.BLOCK_SIZE for row in rows)
            )
            _core.demand(len(eligible) >= 10, "Ten natural older reports are not available")
            chosen = [eligible[round(i * (len(eligible) - 1) / 9)] for i in range(10)]
            historical = []
            for name in chosen:
                row = next(row for row in older[name] if 0 < row["bytes"] <= _core.BLOCK_SIZE)
                historical.append(
                    _core.read_version(
                        reader, row, budget.check_data_deadline, budget.throttle
                    )
                )
            proof = output / "read-proof.jsonl"
            if mode == "full":
                total = _core.read_current_set(
                    reader,
                    names,
                    current,
                    proof,
                    budget.check_data_deadline,
                    budget.throttle,
                    budget.stop.set,
                )
                _core.demand(
                    total == sum(row["bytes"] for row in current.values()),
                    "Complete byte total differs",
                )
                result.update(reportsRead=len(names), bytesRead=total)
            else:
                sample = next(
                    row for row in current.values() if 0 < row["bytes"] <= _core.BLOCK_SIZE
                )
                proof.write_text(
                    json.dumps(
                        _core.read_version(
                            reader, sample, budget.check_data_deadline, budget.throttle
                        )
                    )
                    + "\n"
                )
                result.update(reportsRead=1, bytesRead=sample["bytes"])
            with (
                proof.open("rb") as source,
                gzip.open(output / proof_names[1], "wb") as target,
            ):
                for chunk in iter(lambda: source.read(_core.BLOCK_SIZE), b""):
                    budget.check_data_deadline()
                    target.write(chunk)
            proof.unlink()
            result.update(
                complete=True,
                capturedNames=len(names),
                naturalOlderNames=len(older),
                olderVersionReads=historical,
                blockedWestRequests=transport.blocked,
                capturedCurrentVersions=True,
                atomicSnapshot=False,
                currentWestParity=False,
                wholeMigrationComplete=False,
                completedAt=datetime.now(timezone.utc).isoformat(),
            )
            manifests = []
            for filename in proof_names[:2]:
                data = (output / filename).read_bytes()
                manifests.append(
                    {
                        "file": filename,
                        "bytes": len(data),
                        "sha256": hashlib.sha256(data).hexdigest(),
                    }
                )
            result["proofFiles"] = manifests
            with closing(
                _core.make_client(
                    "east",
                    transport,
                    publication_keys={evidence + name for name in proof_names},
                )
            ) as publisher:
                for filename in proof_names:
                    budget.check_data_deadline()
                    if filename == "completion.json":
                        result["proofReadbackPassed"] = True
                        (output / filename).write_text(
                            json.dumps(result, sort_keys=True) + "\n"
                        )
                    data = (output / filename).read_bytes()
                    response = publisher.put_object(
                        Bucket=_core.BUCKET, Key=evidence + filename, Body=data, ACL="private"
                    )
                    version = response.get("VersionId")
                    _core.demand(is_stored_version(version), "Proof version is missing")
                    response = reader.get_object(
                        Bucket=_core.BUCKET, Key=evidence + filename, VersionId=version
                    )
                    with closing(response["Body"]) as body:
                        check = body.read(len(data) + 1)
                    _core.demand(
                        response.get("VersionId") == version and check == data,
                        "Published proof readback differs",
                    )
            print(
                json.dumps({**result, "proofPrefix": evidence, "proofReadbackPassed": True}),
                flush=True,
            )
        except BaseException:
            budget.stop.set()
            raise


if __name__ == "__main__":
    main()
