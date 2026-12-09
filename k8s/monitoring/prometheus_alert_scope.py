"""Name the Prometheus alerts that the IHV bridge and digest watch, and where they record them.

Each bridge or digest run reads one :class:`AlertScope` from its environment and passes it
to the query, contract, history, and terminal-Job owners.
"""

from __future__ import annotations

from dataclasses import dataclass

from common.config.environment import comma_separated_env, text_env


DEFAULT_ALERT_NAMESPACE = "nrp-thingsboard"
DEFAULT_ALERT_TEAM = "ihv"
BRIDGE_CRONJOB = "ihv-prometheus-alert-email"


@dataclass(frozen=True)
class AlertScope:
    """Hold the alert scope of one bridge or digest run.

    Attributes:
        namespace: Namespace that records bridge and digest alerts and holds their state.
        namespaces: Monitored alert namespaces in configured order, without duplicates. The
            list can be empty. :meth:`require_namespaces` then rejects the scope.
        team: Team label that every monitored alert must carry.
        bridge_cronjob: Bridge CronJob that holds the shared alert-state annotation. The
            scoped queries exclude its own alerts.
    """

    namespace: str = DEFAULT_ALERT_NAMESPACE
    namespaces: tuple[str, ...] = (DEFAULT_ALERT_NAMESPACE,)
    team: str = DEFAULT_ALERT_TEAM
    bridge_cronjob: str = BRIDGE_CRONJOB

    @classmethod
    def from_environment(cls) -> AlertScope:
        """Read the scope from ``PROMETHEUS_ALERT_*`` settings.

        A blank ``PROMETHEUS_ALERT_NAMESPACES`` selects the default namespace. Each other
        unset setting selects its default.

        Returns:
            The scope for one run.
        """

        return cls(
            namespace=text_env("PROMETHEUS_ALERT_NAMESPACE", DEFAULT_ALERT_NAMESPACE),
            namespaces=comma_separated_env(
                "PROMETHEUS_ALERT_NAMESPACES",
                (DEFAULT_ALERT_NAMESPACE,),
                blank_as_missing=True,
                deduplicate=True,
            ),
            team=text_env("PROMETHEUS_ALERT_TEAM", DEFAULT_ALERT_TEAM),
            bridge_cronjob=text_env("PROMETHEUS_ALERT_STATE_OWNER", BRIDGE_CRONJOB),
        )

    def require_namespaces(self) -> None:
        """Reject a scope that names no monitored namespace.

        Raises:
            ValueError: If ``namespaces`` is empty.
        """

        if not self.namespaces:
            raise ValueError("PROMETHEUS_ALERT_NAMESPACES must contain at least one namespace")


__all__ = [
    "BRIDGE_CRONJOB",
    "DEFAULT_ALERT_NAMESPACE",
    "DEFAULT_ALERT_TEAM",
    "AlertScope",
]
