"""Run ChirpStack application-integration synchronization commands.

Protocol-specific commands retain their preflight, mutation, verification, and rollback
policies. This module owns only their shared dry-run arguments, exact secret lookup,
authenticated client construction, handled operator errors, and canonical JSON reporting.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import grpc

from sensors.chirpstack.integrations.application_integrations import (
    ChirpStackIntegrationClient,
)
from sensors.chirpstack.client import load_settings
from common.config.environment import required_raw_env
from common.io.json_helpers import run_json_report_command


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


def run_integration_sync_command(
    argv: Sequence[str] | None = None,
    *,
    parser_builder: Callable[[], argparse.ArgumentParser],
    operation: IntegrationSyncOperation,
    failure_label: str,
) -> int:
    """Run one integration synchronizer through the shared command lifecycle.

    Args:
        argv: Optional command arguments. Process arguments are used when omitted.
        parser_builder: Factory for a fresh, fully composed command-specific argument parser.
        operation: Protocol-specific synchronization policy to execute.
        failure_label: Diagnostic prefix identifying the failed command.

    Returns:
        Zero after a successful canonical report, otherwise one for a handled operator error.

    Raises:
        OSError: If successful report emission fails.
        TypeError: If a successful result cannot be serialized as JSON.
    """

    args = parser_builder().parse_args(argv)

    def run_integration_sync() -> dict[str, Any]:
        """Resolve credentials and dispatch the protocol-specific synchronization."""

        token = required_raw_env(args.token_env)
        synchronizer = ChirpStackIntegrationClient(load_settings(args.chirpstack_env))
        return operation(synchronizer, token, args)

    return run_json_report_command(
        run_integration_sync,
        output_path=None,
        failure_prefix=f"{failure_label} failed",
        handled_errors=(grpc.RpcError, OSError, ValueError),
    )


__all__ = [
    "IntegrationSyncOperation",
    "add_integration_sync_arguments",
    "run_integration_sync_command",
]
