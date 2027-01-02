from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import timedelta

from autotrading.application.flows.errors import TrialHistoryUnavailableError
from autotrading.application.flows.ports import TrialMarketHistoryPort
from autotrading.domain.flows.asset_universe import HISTORY_DAYS, AssetUniverse
from autotrading.domain.flows.cycle_schedule import CycleSchedule
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.trial import BENCHMARK_ASSET, TrialPeriod
from autotrading.domain.flows.trial_history import CandleSpan, TrialAssetHistory, TrialAssetRules, TrialHistory
from autotrading.domain.flows.trial_universe import universe_at

# The hourly candles before the period the longest change in hours of a strategy reads (720 hours).
HOURLY_WARMUP = timedelta(days=31)
DAILY_WARMUP = timedelta(days=HISTORY_DAYS)
NO_CANDLES = "nessuna candela nel periodo"


@dataclass(frozen=True, slots=True)
class LoadTrialHistoryCommand:
    configuration: FlowConfiguration
    period: TrialPeriod
    schedule: CycleSchedule


class LoadTrialHistoryUseCase:
    """The past market of a trial, downloaded once: the daily candles and the hourly candles and funding rates of the
    assets of the flow and of the benchmark (ADR candele-orarie-e-funding-scaricati-una-volta-per-la-prova).

    For an automatic universe the daily candles of every asset quoted today choose, Monday by Monday, whose hours are
    downloaded.
    """

    def __init__(self, market: TrialMarketHistoryPort) -> None:
        self._market = market

    def execute(self, command: LoadTrialHistoryCommand) -> TrialHistory:
        rules = self._market.rules()
        universe = command.configuration.asset_universe
        if universe is None:
            assets = command.configuration.assets
            _require_quoted(assets, rules)
            daily = self._daily(rules, assets, command.period)
        else:
            daily = self._daily(rules, tuple(rules), command.period)
            assets = _ever_chosen(universe, daily, command)
        benchmark = (BENCHMARK_ASSET,) if BENCHMARK_ASSET in rules else ()
        wanted = tuple(dict.fromkeys((*assets, *benchmark)))
        history = TrialHistory(
            {asset: self._hours(daily.assets.get(asset), asset, rules, command.period) for asset in wanted}
        )
        if not any(each.between(command.period.since, command.period.until) for each in history.assets.values()):
            raise TrialHistoryUnavailableError(NO_CANDLES)
        if universe is None:
            return history
        # The universe is chosen among every asset: their daily candles stay.
        return TrialHistory({**daily.assets, **history.assets})

    def _daily(self, rules: Mapping[str, TrialAssetRules], assets: Iterable[str], period: TrialPeriod) -> TrialHistory:
        since = period.since - DAILY_WARMUP
        return TrialHistory(
            {
                asset: TrialAssetHistory(
                    asset, rules[asset], daily=self._market.candles(asset, CandleSpan.DAY, since, period.until)
                )
                for asset in assets
            }
        )

    def _hours(
        self,
        known: TrialAssetHistory | None,
        asset: str,
        rules: Mapping[str, TrialAssetRules],
        period: TrialPeriod,
    ) -> TrialAssetHistory:
        if known is None:
            known = self._daily(rules, (asset,), period).assets[asset]
        since = period.since - HOURLY_WARMUP
        return replace(
            known,
            hourly=self._market.candles(asset, CandleSpan.HOUR, since, period.until),
            funding=self._market.funding(asset, period.since, period.until),
        )


def _require_quoted(assets: Iterable[str], rules: Mapping[str, TrialAssetRules]) -> None:
    missing = next((asset for asset in assets if asset not in rules), None)
    if missing is not None:
        reason = f"asset non quotato: {missing}"
        raise TrialHistoryUnavailableError(reason)


def _ever_chosen(universe: AssetUniverse, daily: TrialHistory, command: LoadTrialHistoryCommand) -> tuple[str, ...]:
    """The assets the universe may take at any update of the trial: those of every day of the period, since with a long
    interval the first cycle from a Monday falls on any day.
    """
    first = command.schedule.first
    days = range((command.period.until - first) // timedelta(days=1) + 1)
    instants = tuple(first + timedelta(days=day) for day in days)
    return tuple(dict.fromkeys(asset for at in instants for asset in universe_at(universe, daily, at)))
