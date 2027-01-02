from autotrading.application.sources.collect_source import CollectedSource
from autotrading.application.sources.errors import SourceUnavailableError
from autotrading.application.sources.ports import CycleSourceAskPort, MarketDataPort, ParallelReadsPort, SourceRequest
from autotrading.application.sources.read_indicators import ReadIndicatorsUseCase
from autotrading.domain.sources.source_catalog import SourceCatalog
from autotrading.domain.sources.source_sample import CycleReference, SourceSample


class CollectReplaySourceUseCase:
    """The indicators of an asset at an instant of the past, read as a cycle reads them, on the candles of the past
    market: nothing is recorded (R4.2.2, ADR la-prova-esegue-il-grafo-del-ciclo-con-porte-simulate).
    """

    def __init__(self, catalog: SourceCatalog, market: MarketDataPort, reads: ParallelReadsPort) -> None:
        self._catalog = catalog
        self._market = market
        self._reads = reads

    def execute(self, ask: CycleSourceAskPort) -> CollectedSource:
        settings = self._catalog.find(ask.source).settings(ask.adapter, ask.parameters)
        reader = ReadIndicatorsUseCase(self._market, self._reads, ask.cycle_minutes)
        cycle = CycleReference(ask.flow_id, ask.planned_at)
        samples = tuple(
            sample
            for asset in ask.assets
            for sample in self._read(reader, SourceRequest(ask.flow_id, asset, settings, ask.asked_at, {}), cycle, ask)
        )
        return CollectedSource(ask.source, ask.adapter, ask.weight, samples)

    @staticmethod
    def _read(
        reader: ReadIndicatorsUseCase, request: SourceRequest, cycle: CycleReference, ask: CycleSourceAskPort
    ) -> tuple[SourceSample, ...]:
        """An asset without a price yet at that instant, as one listed later, has no data: the others keep theirs."""
        try:
            values = reader.execute(request)
        except SourceUnavailableError:
            return ()
        named = (ask.source, ask.adapter)
        return tuple(SourceSample.of(cycle, named, request.asset, value, ask.asked_at) for value in values)
