"""Agent-visible synthetic fixture schemas."""

from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from sentinelops.tools.contracts import Contract, Evidence

type Service = Literal[
    "gateway", "auth", "backend", "database", "cache", "worker", "monitor", "deploy"
]
type StateFlag = Literal[
    "account_enabled",
    "sessions_active",
    "connected",
    "config_valid",
    "release_healthy",
    "process_healthy",
    "policy_valid",
    "capacity_normal",
]

DEPENDENCIES: dict[Service, tuple[Service, ...]] = {
    "gateway": ("auth", "backend"),
    "auth": ("database",),
    "backend": ("database", "cache", "worker"),
    "database": (),
    "cache": (),
    "worker": ("database",),
    "monitor": ("gateway", "auth", "backend", "database", "cache", "worker"),
    "deploy": (),
}


class ServiceState(Contract):
    service: Service
    dependencies: tuple[Service, ...]
    account_enabled: bool = True
    sessions_active: bool = True
    connected: bool = True
    config_valid: bool = True
    release_healthy: bool = True
    process_healthy: bool = True
    policy_valid: bool = True
    capacity_normal: bool = True
    backup_available: bool = True
    restart_available: bool = True
    critical: bool = False


class Attributes(Contract):
    code: str = Field(max_length=80)
    subject: str | None = Field(default=None, max_length=80)
    peer: Service | None = None
    value: float | None = None
    unit: str | None = Field(default=None, max_length=24)
    event_type: Literal["authentication", "authorization", "policy_change"] | None = None


class Record(Evidence):
    observation: str = Field(max_length=1_500)
    service: Service
    evidence_type: Literal[
        "application_log",
        "authentication_log",
        "security_alert",
        "cpu",
        "memory",
        "latency",
        "errors",
        "queue",
        "request_volume",
        "deployment",
        "dependency",
        "configuration",
        "network",
    ]
    attributes: Attributes


class Snapshot(Contract):
    schema_version: Literal[1] = 1
    snapshot_id: str = Field(pattern=r"^[0-9a-f]{24}$")
    alert_at: AwareDatetime
    alert_service: Service
    alert_summary: str
    services: tuple[ServiceState, ...]
    records: tuple[Record, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_references(self) -> "Snapshot":
        services = {state.service: state.dependencies for state in self.services}
        if len(self.services) != len(DEPENDENCIES) or services.keys() != DEPENDENCIES.keys():
            raise ValueError("invalid synthetic topology")
        for name, peers in services.items():
            if len(peers) != len(set(peers)) or not set(peers) <= set(DEPENDENCIES[name]):
                raise ValueError("invalid dependency edge")
        recorded_edges = {
            (row.service, row.attributes.peer)
            for row in self.records
            if row.evidence_type == "dependency"
        }
        if recorded_edges != {(name, peer) for name, peers in services.items() for peer in peers}:
            raise ValueError("dependency evidence differs from snapshot")
        if len({row.evidence_id for row in self.records}) != len(self.records):
            raise ValueError("duplicate evidence IDs")
        times = [row.observed_at for row in self.records]
        if times != sorted(times) or times[-1] > self.alert_at:
            raise ValueError("evidence must be ordered and available at alert time")
        return self
