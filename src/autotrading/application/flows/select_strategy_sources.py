from collections.abc import Sequence

from autotrading.application.flows.errors import InvalidFlowSettingError
from autotrading.application.flows.ports import AdapterRequest, SourceCatalogPort, SourceSettingsPort
from autotrading.domain.flows.classic_strategy import DailyVolatility, StrategyReading, StrategySource
from autotrading.domain.flows.flow_setting import FlowSetting
from autotrading.domain.flows.selections import AdapterParameterValue, SourceSelection
from autotrading.domain.sources.errors import SourceNotAvailableError
from autotrading.domain.sources.long_trend import TREND_DAYS, VOLATILITY_DAYS
from autotrading.domain.sources.regime_data import CHANGE_HOURS
from autotrading.domain.sources.source_catalog import SourceCatalog
from autotrading.domain.sources.timeframe_series import TIMEFRAME_SERIES_PARAMETERS


class SelectStrategySourcesUseCase:
    """The sources a classic strategy activates: each read by the first adapter the catalog offers for it, with the
    parameters that ask what the strategy reads, checked as the sources the user chooses (R7.1.1, ADR
    tipo-di-strategia-e-forza-relativa-deterministica). The parameters are those the sources declare (ADR
    parametri-delle-fonti-come-liste-libere): the change in hours, or in days beyond the hours, and the days of the
    volatility. The series of the two timeframes are always off: no strategy reads them, and their candles weigh on the
    limit of the requests of the exchange (ADR flussi-classici-senza-le-serie-dei-timeframe).
    """

    def __init__(self, catalog: SourceCatalogPort, select: SourceSettingsPort) -> None:
        self._catalog = catalog
        self._select = select

    def execute(self, sources: Sequence[StrategySource]) -> tuple[SourceSelection, ...]:
        catalog = self._catalog.execute()
        return tuple(self._selected(source, _adapter_of(catalog, source)) for source in sources)

    def _selected(self, source: StrategySource, adapter: str) -> SourceSelection:
        parameters = {**_parameters_of(source.reading), **_no_timeframe_series()}
        return self._select.execute(source.name, (AdapterRequest(adapter, None, parameters),))


def _parameters_of(reading: StrategyReading) -> dict[str, AdapterParameterValue]:
    if isinstance(reading, DailyVolatility):
        return {VOLATILITY_DAYS.key: (reading.days,)}
    if reading.in_days:
        return {TREND_DAYS.key: (reading.days,)}
    return {CHANGE_HOURS.key: (reading.hours,)}


def _no_timeframe_series() -> dict[str, AdapterParameterValue]:
    return {switch.key: 0 for switch in TIMEFRAME_SERIES_PARAMETERS}


def _adapter_of(catalog: SourceCatalog, source: StrategySource) -> str:
    try:
        offered = catalog.find(source.name)
    except SourceNotAvailableError as error:
        raise InvalidFlowSettingError(str(error), FlowSetting.SOURCES) from error
    return offered.adapters[0].name
