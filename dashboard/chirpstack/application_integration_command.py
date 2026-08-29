"""Run ChirpStack application-integration synchronization commands.

Protocol-specific commands retain their preflight, mutation, verification, and rollback
policies. This module owns only their shared dry-run arguments, exact secret lookup,
authenticated client construction, handled operator errors, and canonical JSON reporting.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping, Sequence
import os
from pathlib import Path
import sys
from typing import Any

import grpc

from dashboard.chirpstack.application_integrations import ChirpStackIntegrationClient
from dashboard.chirpstack.client import load_settings
from scripts.json_helpers import emit_json_report


IntegrationSyncOperation = Callable[
    [ChirpStackIntegrationClient, str, argparse.Namespace],
    dict[str, Any],
]


def add_integration_sync_arguments(
    parser: argparse.ArgumentParser,
    *,
    default_token_env: str,
    token_help: str | None = None,
) -> argparse.ArgumentParser:
    """Add the arguments shared by application-integration synchronizers.

    Args:
        parser: Command parser receiving the shared arguments.
        default_token_env: Default environment-variable name containing the exact secret.
        token_help: Optional command-specific help for the secret selector.

    Returns:
        The supplied parser for continued command-specific composition.
    """

    parser.add_argument("--chirpstack-env", type=Path, default=Path(".env"))
    parser.add_argument("--token-env", default=default_token_env, help=token_help)
    parser.add_argument("--apply", action="store_true")
    return parser


def required_integration_secret(
    name: str,
    environ: Mapping[str, str] | None = None,
) -> str:
    """Return one required integration secret without changing its exact bytes.

    Args:
        name: Environment-variable name containing the integration credential.
        environ: Optional environment mapping; process values are used when omitted.

    Returns:
        The exact configured secret, including any significant surrounding whitespace.

    Raises:
        ValueError: If the selected environment variable is absent or empty.
    """

    values = os.environ if environ is None else environ
    secret = values.get(name, "")
    if not secret:
        raise ValueError(f"{name} is required")
    return secret


def run_integration_sync_command(
    parser: argparse.ArgumentParser,
    operation: IntegrationSyncOperation,
    *,
    failure_label: str,
    argv: Sequence[str] | None = None,
) -> int:
    """Run one integration synchronizer through the shared command lifecycle.

    Args:
        parser: Fully composed command-specific argument parser.
        operation: Protocol-specific synchronization policy to execute.
        failure_label: Diagnostic prefix identifying the failed command.
        argv: Optional command arguments. Process arguments are used when omitted.

    Returns:
        Zero after a successful canonical report, otherwise one for a handled operator error.

    Raises:
        OSError: If successful report emission fails.
        TypeError: If a successful result cannot be serialized as JSON.
    """

    args = parser.parse_args(argv)
    try:
        token = required_integration_secret(args.token_env)
        synchronizer = ChirpStackIntegrationClient(load_settings(args.chirpstack_env))
        result = operation(synchronizer, token, args)
    except (grpc.RpcError, OSError, ValueError) as error:
        print(f"{failure_label} failed: {error}", file=sys.stderr)
        return 1
    emit_json_report(result)
    return 0


__all__ = [
    "IntegrationSyncOperation",
    "add_integration_sync_arguments",
    "required_integration_secret",
    "run_integration_sync_command",
]
