from pathlib import Path

root = Path("tmp/task-credential-containment")
p = Path("TODO.md")
s = p.read_text()
s = s.replace(
    "  containment remains in progress. Evidence is in `tmp/task-credential-containment/`.",
    (
        "  containment remains in progress. Rotated 26 archive tokens and both collector t"
        "okens.\n  Updated both archive and ChirpStack variables, plus the Weather.gov and"
        " PurpleAir Secrets.\n  Old-token rejection and new-token acceptance passed for al"
        "l 28 replacements. Replay resumed.\n  RAK12027 has no mapped token consumer. Its "
        "producer location or inactive status requires\n  user input before rotation. Evid"
        "ence is in `tmp/task-credential-containment/`."
    ),
)
needle = "## Pending Tasks\n"
s = s.replace(
    needle,
    needle
    + (
        "\n- [ ] Replace or renew the archive verifier key before `2026-10-10T15:25:32.157"
        "000+00:00`.\n      Its current permissions remain tenant-admin. Implement strict "
        "read-only verification\n      through an operation and device allowlist before cl"
        "aiming reduced permissions. Preserve\n      credential identity checks and verifi"
        "ed replay. See the credential transport review.\n\n- [ ] Diagnose the combined cr"
        "edential inventory helper's remote timeouts before reuse.\n      Three runs stopp"
        "ed before any remote output. Separate SSH, input, database and exact\n      remot"
        "e-stage probes passed. The cause is unproven. Scripts and evidence are in\n      "
        "`tmp/task-credential-containment/`.\n"
    ),
    1,
)
p.write_text(s)
p = Path("sensors/chirpstack/credential-transport-review-2026-09-09.md")
s = p.read_text()
s += (
    "\nRotated 26 device tokens shared by ChirpStack and the archive. Replay was paused wh"
    "ile the\nraw archive remained active. Updated both database variable records for each"
    " device, then\nresumed replay. The runtime role has read-only access to the ChirpStac"
    "k device table. An\ninitial lock attempt failed before any token changed. The update "
    "used the existing PostgreSQL\nmaintenance credentials without changing runtime grants"
    ". All 26 old tokens returned HTTP 401,\nand all 26 replacements returned HTTP 200 for"
    " device attribute reads.\n\nRotated the Weather.gov and PurpleAir device tokens and u"
    "pdated their Kubernetes Secrets.\nBoth schedules were suspended with no active Jobs d"
    "uring replacement, then restored. Old-token\nrejection and new-token acceptance passe"
    "d for both devices. Started one verification Job\nfor each collector. PurpleAir compl"
    "eted successfully. Weather.gov verification remains in\nprogress. Fleet storage check"
    "s also remain in progress.\n\nThe RAK12027 seismic token has no reference in the scan"
    "ned Kubernetes resources, ChirpStack\nvariables or archive snapshots. Its producer lo"
    "cation or inactive status requires user input\nbefore rotation. That token remains un"
    "changed. Do not restore revoked credentials from\nhistorical cutover backups. Full cr"
    "edential containment remains open.\n"
)
p.write_text(s)
p = Path("CHANGELOG.md")
s = p.read_text().replace(
    "  expiration and the remaining device-token containment work.",
    (
        "  expiration. Rotate 28 mapped device tokens and update their producers. Keep the"
        " RAK token\n  open pending its producer location or inactive status."
    ),
)
p.write_text(s)
