from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import timedelta
from uuid import UUID

from autotrading.application.sources.collect_source import CollectedSource, Reader, targets_of
from autotrading.application.sources.errors import SourceHistoryUnavailableError, SourceUnavailableError
from autotrading.application.sources.ports import (
    CycleSourceAskPort,
    RecordedSamplesPort,
    SourceReaderPort,
    SourceRequest,
)
from autotrading.domain.sources.source_catalog import SourceCatalog
from autotrading.domain.sources.source_parameter import SourceParameterValue
from autotrading.domain.sources.source_sample import CycleReference, SourceSample, samples_of_instant

# What the past does not keep, whatever the market of the trial answers.
UNKNOWN_IN_THE_PAST = frozenset({"open_interest"})


@dataclass(frozen=True, slots=True)
class ReplaySources:
    """Where a trial reads the sources: the values the real cycles of its flow recorded, then the readers of the
    adapters that keep their past.
    """

    flow_id: UUID
    recorded: RecordedSamplesPort
    readers: Mapping[Reader, SourceReaderPort]


class CollectReplaySourceUseCase:
    """An adapter of an active source at an instant of the past: for every asset the values a real cycle of the flow
    recorded for that instant, otherwise those its history gives; nothing is recorded (R4.2.1, R4.2.2, ADR
    prove-dei-flussi-discrezionali).
    """

    def __init__(self, catalog: SourceCatalog, sources: ReplaySources) -> None:
        self._catalog = catalog
        self._sources = sources

    def execute(self, ask: CycleSourceAskPort) -> CollectedSource:
        offered = self._catalog.find(ask.source)
        settings = offered.settings(ask.adapter, ask.parameters)
        recorded = self._recorded(ask)
        reader = self._sources.readers.get((offered.name, ask.adapter))
        samples: list[SourceSample] = []
        for asset in targets_of(offered, ask.assets):
            of_asset = [sample for sample in recorded if sample.asset == asset]
            known = samples_of_instant(of_asset, ask.planned_at, timedelta(minutes=ask.cycle_minutes))
            if known:
                cycle = CycleReference(ask.flow_id, ask.planned_at)
                samples.extend(replace(sample, cycle=cycle) for sample in known)
                continue
            if reader is not None:
                samples.extend(self._read(reader, ask, asset, settings))
        if not samples and reader is None:
            raise SourceHistoryUnavailableError
        return CollectedSource(ask.source, ask.adapter, ask.weight, tuple(samples))

    def _recorded(self, ask: CycleSourceAskPort) -> Sequence[SourceSample]:
        since = ask.planned_at - timedelta(minutes=ask.cycle_minutes)
        samples = self._sources.recorded.samples_of(self._sources.flow_id, since, ask.planned_at)
        return [sample for sample in samples if (sample.source, sample.adapter) == (ask.source, ask.adapter)]

    @staticmethod
    def _read(
        reader: SourceReaderPort,
        ask: CycleSourceAskPort,
        asset: str | None,
        settings: Mapping[str, SourceParameterValue],
    ) -> tuple[SourceSample, ...]:
        """An asset without a price yet at that instant, as one listed later, has no data: the others keep theirs."""
        try:
            values = reader.execute(SourceRequest(None, asset, settings, ask.asked_at))
        except SourceUnavailableError:
            return ()
        cycle = CycleReference(ask.flow_id, ask.planned_at)
        named = (ask.source, ask.adapter)
        samples = (SourceSample.of(cycle, named, asset, value, ask.asked_at) for value in values)
        return tuple(replace(sample, values=_known_then(sample.values)) for sample in samples)


def _known_then(values: Mapping[str, str]) -> Mapping[str, str]:
    return {name: value for name, value in values.items() if name not in UNKNOWN_IN_THE_PAST}
