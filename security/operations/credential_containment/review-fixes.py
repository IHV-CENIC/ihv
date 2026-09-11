from pathlib import Path

r = Path("tmp/task-credential-containment")
p = r / "run-archive-rotation.py"
s = p.read_text().replace("import subprocess,shlex,json", "import subprocess,shlex,json,os")
s = s.replace(
    (
        "(root/'archive-rotation-error.secret.txt').write_text(r.stderr);(root/'archive-ro"
        "tation-error.secret.txt').chmod(0o600)"
    ),
    (
        "fd=os.open(root/'archive-rotation-error.secret.txt',os.O_WRONLY|os.O_CREAT|os.O_T"
        "RUNC,0o600)\n os.fchmod(fd,0o600)\n with os.fdopen(fd,'w') as error_file:error_fi"
        "le.write(r.stderr)"
    ),
)
p.write_text(s)
for name in ("run-storage-verification.py", "run-fixed-verification.py"):
    p = r / name
    s = p.read_text().replace("import subprocess", "import subprocess,os", 1)
    s = s.replace(
        (
            "if r.returncode:(root/'storage-error.secret.txt').write_text(r.stderr);(root/"
            "'storage-error.secret.txt').chmod(0o600)"
        ),
        (
            "if r.returncode:\n fd=os.open(root/'storage-error.secret.txt',os.O_WRONLY|os."
            "O_CREAT|os.O_TRUNC,0o600)\n os.fchmod(fd,0o600)\n with os.fdopen(fd,'w') as e"
            "rror_file:error_file.write(r.stderr)"
        ),
    )
    p.write_text(s)
p = Path("sensors/chirpstack/credential-transport-review-2026-09-09.md")
s = p.read_text().replace(
    (
        "Retained\ngateway logs matched 27 currently valid device tokens; the tenant-admin"
        " key could retrieve all\n29 tenant devices' credentials."
    ),
    (
        "Before rotation,\nretained gateway logs matched 27 then-valid device tokens. The "
        "exposed tenant-admin key could\nretrieve all 29 tenant devices' credentials."
    ),
)
s = s.replace(
    (
        "each collector. PurpleAir completed successfully. Weather.gov verification remain"
        "s in progress.\nFleet storage checks also remain in progress."
    ),
    (
        "each collector. Both completed. Weather.gov wrote 309 observations. PurpleAir wro"
        "te one\nobservation to ThingsBoard and one to InfluxDB.\n\nVerified stored values"
        " for the same 25 archived frames after replay resumed. Seven samples\ninitially a"
        "waited storage during backlog recovery. The ledger showed their delivery progress"
        ",\nand the repeat check passed for all 25. These cover all 25 active archive devi"
        "ces by DevEUI.\nApogee uses DevEUI `a8404117585fd05d`; its archived source label "
        "is `SDI-12-LS-US915-6`.\nEM300-DI has authentication proof only. It has no recent"
        " sample and remains outside the\nproject's reconciliation and recovery scope. No "
        "new EM300-DI telemetry was written for this\ncheck. The 14 focused transport and "
        "replay tests passed. Repository lint, Mypy and prose checks\nalso passed."
    ),
)
p.write_text(s)
p = Path("TODO.md")
s = p.read_text().replace(
    (
        "or inactive status requires user input before rotation. Fleet storage verificatio"
        "n remains\n  in progress. Evidence is in `tmp/task-credential-containment/`."
    ),
    (
        "or inactive status requires user input before rotation. Stored-value checks passe"
        "d for 25\n  fixed frames covering all active archive DevEUIs. EM300-DI has authen"
        "tication proof only.\n  The 14 focused tests and repository lint passed. Evidence"
        " is in\n  `tmp/task-credential-containment/`."
    ),
)
needle = "- [ ] Diagnose the combined credential inventory helper"
pos = s.index(needle)
s = (
    s[:pos]
    + (
        "- [ ] Make the collector-token maintenance helper resumable before reuse. Reconci"
        "le old/new\n      server and Secret states while keeping incomplete producers sus"
        "pended. The September 10\n      cutover completed for both collectors; this is fa"
        "ilure-recovery hardening for the helper\n      in `tmp/task-credential-containmen"
        "t/rotate-collector-tokens.py`.\n\n"
    )
    + s[pos:]
)
p.write_text(s)
