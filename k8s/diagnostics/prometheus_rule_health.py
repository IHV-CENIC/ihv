"""Report the evaluation health of named Prometheus rule groups.

Use it after a PrometheusRule change. The report keeps each rule's health, last error, state,
and active alerts. The command exits 1 when a named group is missing, or when one of its rules
reports a health other than ``ok`` or a last error. With ``--output -``, the report goes to
standard output and the count line to standard error. ``--via-pod`` sends the request from a
Pod, as in ``prometheus_query``.
"""

from __future__ import annotations

import argparse
import sys
from typing import Any

from k8s.diagnostics.prometheus_query import STDOUT, add_common_options, request, write_report


def rule_health(groups: list[dict[str, Any]], names: list[str]) -> dict[str, Any]:
    """Summarize the named groups from a Prometheus ``rules`` response.

    Args:
        groups: ``data.groups`` from the rules API.
        names: Group names to report. A name can match more than one group.

    Returns:
        Each matching group with its rules, the names that match no group, and each failing
        rule as ``[group, rule]``.
    """

    report = [
        {
            "group": group["name"],
            "file": group.get("file"),
            "lastEvaluation": group.get("lastEvaluation"),
            "rules": [
                {
                    "name": rule["name"],
                    "health": rule.get("health"),
                    "error": rule.get("lastError"),
                    "state": rule.get("state"),
                    "alerts": rule.get("alerts", []),
                }
                for rule in group["rules"]
            ],
        }
        for group in groups
        if group["name"] in names
    ]
    found = {group["group"] for group in report}
    return {
        "groups": report,
        "missing": [name for name in names if name not in found],
        "failing": [
            [group["group"], rule["name"]]
            for group in report
            for rule in group["rules"]
            if rule["health"] != "ok" or rule["error"]
        ],
    }


def main(argv: list[str] | None = None) -> int:
    """Read the rules API once, write the report, and return 1 for a missing or bad rule."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", action="append", required=True, help="Rule group name")
    add_common_options(parser)
    args = parser.parse_args(argv)
    payload = request(args.url, "rules", {}, args.timeout, args.via_pod)
    report = rule_health(payload["data"]["groups"], args.group)
    write_report(args.output, report)
    print(
        f"{len(report['groups'])} groups, {len(report['missing'])} missing, "
        f"{len(report['failing'])} failing rules. Report: {args.output}",
        file=sys.stderr if args.output == STDOUT else sys.stdout,
    )
    return 1 if report["missing"] or report["failing"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
