"""Normalize Dragino decoder outputs to the numeric ThingsBoard telemetry contract."""

from __future__ import annotations

import re


_FIXED_ASSIGNMENT = re.compile(
    r"^(?P<prefix>\s*[^/\n;]+?=)(?P<value>[^;\n]*\.toFixed\(\d+\))(?P<suffix>;.*)$",
    re.MULTILINE,
)
_SE0X_FLAG_LOOP_END = "\t}\n\tvar value=bytes[2]<<8 | bytes[3];"
_SE0X_NUMERIC_FLAG_LOOP_END = (
    "\t}\n\tdata.s_flag=Number(data.s_flag);\n\tvar value=bytes[2]<<8 | bytes[3];"
)
_SE01_DATALOG_DECLARATION_BOUNDARY = "\tvar value;\n\tvar mod;"
_SE01_DATALOG_DECLARED_BOUNDARY = "\tvar data_sum;\n\tvar value;\n\tvar mod;"


def normalize_dragino_numeric_types(profile_name: str, script: str) -> tuple[str, int]:
    """Return a decoder whose numeric telemetry is emitted as JavaScript numbers."""

    if profile_name not in {"SE01-LS", "SE0X-LS"}:
        raise ValueError(f"unsupported Dragino profile: {profile_name}")

    def replace_assignment(match: re.Match[str]) -> str:
        """Wrap one decoder assignment in ``Number`` unless it already converts.

        An assignment that already calls ``Number`` or ``parseFloat`` is left alone, so
        repeated hardening does not nest conversions.
        """

        value = match.group("value")
        if value.lstrip().startswith(("Number(", "parseFloat(")):
            return match.group(0)
        return f"{match.group('prefix')}Number({value}){match.group('suffix')}"

    normalized, assignment_count = _FIXED_ASSIGNMENT.subn(replace_assignment, script)
    change_count = assignment_count
    if profile_name == "SE0X-LS":
        if _SE0X_NUMERIC_FLAG_LOOP_END not in normalized:
            if _SE0X_FLAG_LOOP_END not in normalized:
                raise ValueError("SE0X s_flag loop boundary changed")
            normalized = normalized.replace(
                _SE0X_FLAG_LOOP_END,
                _SE0X_NUMERIC_FLAG_LOOP_END,
                1,
            )
            change_count += 1

    expected_minimum = 4 if profile_name == "SE01-LS" else 5
    if change_count < expected_minimum:
        raise ValueError(
            f"{profile_name} numeric decoder contract changed: only {change_count} edits"
        )
    return normalized, change_count


def declare_se01_datalog_accumulator(script: str) -> tuple[str, bool]:
    """Declare the vendor FPort 3 accumulator required by strict-mode ChirpStack."""

    if _SE01_DATALOG_DECLARED_BOUNDARY in script:
        return script, False
    if "else if(fPort==3)" not in script:
        raise ValueError("SE01 FPort 3 decoder branch is absent")
    if _SE01_DATALOG_DECLARATION_BOUNDARY not in script:
        raise ValueError("SE01 decoder declaration boundary changed")
    return (
        script.replace(
            _SE01_DATALOG_DECLARATION_BOUNDARY,
            _SE01_DATALOG_DECLARED_BOUNDARY,
            1,
        ),
        True,
    )


__all__ = ["declare_se01_datalog_accumulator", "normalize_dragino_numeric_types"]
