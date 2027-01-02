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
        reader = self._sources.readers.get((offered.name, ask.adapter))
        samples = self._samples_of(ask, targets_of(offered, ask.assets), reader, settings)
        if not samples and reader is None:
            raise SourceHistoryUnavailableError
        return CollectedSource(ask.source, ask.adapter, ask.weight, samples)

    def _samples_of(
        self,
        ask: CycleSourceAskPort,
        assets: tuple[str | None, ...],
        reader: SourceReaderPort | None,
        settings: Mapping[str, SourceParameterValue],
    ) -> tuple[SourceSample, ...]:
        """Asset by asset: what was recorded for the instant, otherwise what the history gives."""
        recorded = self._recorded(ask)
        return tuple(
            sample
            for asset in assets
            for sample in self._recorded_at(ask, recorded, asset) or self._past(ask, asset, reader, settings)
        )

    def _recorded(self, ask: CycleSourceAskPort) -> Sequence[SourceSample]:
        since = ask.planned_at - timedelta(minutes=ask.cycle_minutes)
        samples = self._sources.recorded.samples_of(self._sources.flow_id, since, ask.planned_at)
        return [sample for sample in samples if (sample.source, sample.adapter) == (ask.source, ask.adapter)]

    @staticmethod
    def _recorded_at(
        ask: CycleSourceAskPort, recorded: Sequence[SourceSample], asset: str | None
    ) -> tuple[SourceSample, ...]:
        """What a real cycle collected of the asset for the instant, as of the cycle of the trial."""
        of_asset = [sample for sample in recorded if sample.asset == asset]
        known = samples_of_instant(of_asset, ask.planned_at, timedelta(minutes=ask.cycle_minutes))
        cycle = CycleReference(ask.flow_id, ask.planned_at)
        return tuple(replace(sample, cycle=cycle) for sample in known)

    @staticmethod
    def _past(
        ask: CycleSourceAskPort,
        asset: str | None,
        reader: SourceReaderPort | None,
        settings: Mapping[str, SourceParameterValue],
    ) -> tuple[SourceSample, ...]:
        """An asset without a price yet at that instant, as one listed later, has no data: the others keep theirs."""
        if reader is None:
            return ()
        try:
            values = reader.execute(SourceRequest(None, asset, settings, ask.asked_at))
        except SourceUnavailableError:
            return ()
        cycle = CycleReference(ask.flow_id, ask.planned_at)
        named = (ask.source, ask.adapter)
        samples = (SourceSample.of(cycle, named, asset, value, ask.asked_at) for value in values)
        return tuple(sample.as_known_in_the_past() for sample in samples)
