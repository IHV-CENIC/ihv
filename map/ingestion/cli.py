"""Parse, execute, and render the map-ingestion command-line interface.

Command selection and request adaptation live in :mod:`map.ingestion.cli_commands`; this module
owns only the process entrypoint contract.
"""

from __future__ import annotations

import map.ingestion.cli_commands as _cli_commands
import map.ingestion.cli_parser as _cli_parser
from scripts.json_helpers import emit_json_report


def main(argv: list[str] | None = None) -> int:
    """Run the command-line interface.

    Args:
        argv: Optional explicit argument list to parse instead of ``sys.argv``.

    Returns:
        Process exit code for the CLI invocation.
    """

    args = _cli_parser.build_parser().parse_args(argv)
    result = _cli_commands.run_command(args)
    emit_json_report(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["main"]
