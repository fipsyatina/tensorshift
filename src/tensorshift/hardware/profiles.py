"""All times use seconds on one UTC or synthetic clock, all memory uses bytes."""

from dataclasses import KW_ONLY, dataclass
from math import isfinite


def _amount(value: object) -> bool:
    return type(value) is int and 0 <= value < 2**63


def _finite(value: object) -> bool:
    return (
        type(value) in (float, int)
        and isinstance(value, (float, int))
        and isfinite(value)
        and value >= 0
    )


@dataclass(frozen=True)
class Target:
    target_id: str
    kind: str
    placement: str
    model_revision: str
    quote_nusd: int | None
    _: KW_ONLY
    runtime: str = "emulator"
    precision: str = "unknown"
    context: int = 2048
    profile_version: str = "hardware-v1"
    price_version: str = "sim-v1"
    max_active: int = 1
    queue_limit: int = 16
    requirements: tuple[tuple[str, int], ...] = ()
    allowlisted: bool = False
    ready: bool = True
    quality: float | None = None
    energy_bound_j: float | None = None
    energy_scope: str | None = None
    load_state: str = "unknown"
    backend_revision: str | None = None
    tasks: tuple[str, ...] = ("extract_order",)

    @property
    def external(self) -> bool:
        return self.placement != "host" or self.kind == "api"

    def __post_init__(self) -> None:
        if (
            not self.target_id
            or len(self.target_id) > 64
            or not self.model_revision
            or self.kind not in ("apple_silicon", "nvidia", "cpu", "api", "unknown")
            or self.placement not in ("host", "remote", "provider")
            or not self.profile_version
            or not self.runtime
            or not self.price_version
            or not _amount(self.context)
            or not self.context
            or not _amount(self.max_active)
            or not self.max_active
            or not _amount(self.queue_limit)
            or len(dict(self.requirements)) != len(self.requirements)
            or any(not pool or not _amount(size) for pool, size in self.requirements)
        ):
            raise ValueError("Invalid resource profile or duplicate memory pool")


@dataclass(frozen=True)
class Reading:
    """One view of the target. Reflected IDs identify allocations already in this sample."""

    target_id: str
    observed_at: float
    available_at: float
    queue: int | None
    active: int | None
    wait_ms: float | None
    service_ms: float | None
    _: KW_ONLY
    memory: tuple[tuple[str, int | None], ...] = ()
    utilization: tuple[tuple[str, float | None], ...] = ()
    rate_per_s: float | None = None
    oldest_wait_ms: float | None = None
    source: str = "simulated"
    profile_version: str = "hardware-v1"
    cadence_s: float | None = 1
    reflected: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if (
            not self.target_id
            or not self.source
            or not isfinite(self.observed_at)
            or not isfinite(self.available_at)
            or self.observed_at > self.available_at
            or len(dict(self.memory)) != len(self.memory)
            or len(dict(self.utilization)) != len(self.utilization)
            or any(
                not key or (value is not None and not _amount(value))
                for key, value in self.memory
            )
            or any(
                not key or (value is not None and (not _finite(value) or value > 1))
                for key, value in self.utilization
            )
            or any(
                value is not None and not _amount(value)
                for value in (self.queue, self.active)
            )
            or any(
                value is not None and not _finite(value)
                for value in (
                    self.wait_ms,
                    self.service_ms,
                    self.rate_per_s,
                    self.oldest_wait_ms,
                )
            )
            or (
                self.cadence_s is not None
                and (not _finite(self.cadence_s) or self.cadence_s == 0)
            )
        ):
            raise ValueError("Invalid resource reading")

    def age(self, now: float) -> float | None:
        return (
            now - self.observed_at
            if isfinite(now) and now >= self.available_at
            else None
        )


def guard(
    target: Target,
    reading: Reading | None,
    *,
    now: float,
    privacy: str,
    budget_nusd: int,
    remaining_ms: float,
    allow_external: bool = False,
    context_units: int = 128,
    energy_cap_j: float | None = None,
    max_age_s: float = 15,
    quality_floor: float = 0.90,
    task: str = "extract_order",
) -> str | None:
    """A forecast cannot override an exclusion. The caller supplies remaining caps."""
    if privacy not in ("allowed", "local_only") or (
        target.external and privacy != "allowed"
    ):
        return "privacy"
    if target.external and not allow_external:
        return "external_disabled"
    if target.external and not target.allowlisted:
        return "allowlist"
    if task not in target.tasks:
        return "capability"
    if not target.ready or target.kind == "unknown":
        return "unavailable"
    if (
        target.quality is None
        or not isfinite(target.quality)
        or not 0 <= quality_floor <= target.quality <= 1
    ):
        return "quality"
    if not _amount(context_units) or not 0 < context_units <= target.context:
        return "context"
    if (
        target.quote_nusd is None
        or not _amount(target.quote_nusd)
        or not _amount(budget_nusd)
        or target.quote_nusd > budget_nusd
    ):
        return "budget"
    if energy_cap_j is not None:
        bound = target.energy_bound_j
        if not target.energy_scope or bound is None or not _finite(bound):
            return "energy_unknown"
        if not _finite(energy_cap_j) or bound > energy_cap_j:
            return "energy"
    if not reading:
        return "missing"
    if (reading.target_id, reading.profile_version) != (
        target.target_id,
        target.profile_version,
    ):
        return "profile"
    age = reading.age(now)
    if age is None:
        return "unavailable_sample"
    if not _finite(max_age_s) or age > max_age_s:
        return "stale"
    if reading.active is None or reading.queue is None:
        return "capacity_unknown"
    if (
        reading.active > target.max_active
        or reading.queue > target.queue_limit
        or reading.active + reading.queue >= target.max_active + target.queue_limit
    ):
        return "capacity"
    pools = dict(reading.memory)
    for pool, required in target.requirements:
        free = pools.get(pool)
        if free is None:
            return "memory_unknown"
        if free < required:
            return "memory"
    if reading.service_ms is None or reading.wait_ms is None:
        return "latency_unknown"
    if not _finite(remaining_ms) or reading.service_ms + reading.wait_ms > min(
        remaining_ms, 5000
    ):
        return "deadline"
    return None
