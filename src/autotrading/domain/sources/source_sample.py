from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from autotrading.domain.sources.errors import InvalidSourceSampleError


@dataclass(frozen=True, slots=True)
class SourceValue:
    """What a source read for one asset, or for the whole market, and the instant the data refers to (R1.3.8).

    The reference instant belongs to the data, such as the close of a candle or the publication of a story.
    """

    reference_at: datetime
    values: Mapping[str, str]


@dataclass(frozen=True, slots=True)
class CycleReference:
    """The cycle that collected the data: a cycle is the planned instant of its flow (ADR 0041)."""

    flow_id: UUID
    planned_at: datetime


@dataclass(frozen=True, slots=True)
class SourceSample:
    """One value collected by a source in a cycle, kept for replays and analyses (R1.3.8)."""

    cycle: CycleReference
    source: str
    # The adapter of the source that read the value (R4.1.1).
    adapter: str
    asset: str | None
    reference_at: datetime
    collected_at: datetime
    values: Mapping[str, str]

    def __post_init__(self) -> None:
        instants = (self.cycle.planned_at, self.reference_at, self.collected_at)
        if any(instant.tzinfo is None for instant in instants):
            raise InvalidSourceSampleError

    @classmethod
    def of(
        cls,
        cycle: CycleReference,
        reader: tuple[str, str],
        asset: str | None,
        value: SourceValue,
        collected_at: datetime,
    ) -> SourceSample:
        """The value read by the reader, the source and its adapter, for the asset or the whole market."""
        source, adapter = reader
        return cls(cycle, source, adapter, asset, value.reference_at, collected_at, dict(value.values))


# A punctual cycle collects its data within a minute of its planned instant (R1.2.1).
PUNCTUALITY = timedelta(seconds=60)


def samples_of_instant(recorded: Sequence[SourceSample], at: datetime, interval: timedelta) -> tuple[SourceSample, ...]:
    """The values the cycle in force at a past instant collected: the latest real cycle planned by then, within one
    interval before it, and nothing collected later than a punctual cycle of that instant would (R4.2.1, ADR
    prove-dei-flussi-discrezionali).
    """
    known = [
        sample
        for sample in recorded
        if at - interval < sample.cycle.planned_at <= at and sample.collected_at <= at + PUNCTUALITY
    ]
    latest = max((sample.cycle.planned_at for sample in known), default=None)
    return tuple(sample for sample in known if sample.cycle.planned_at == latest)
