"""A trial of a flow on the past: what was asked, and where it stands (R4.2.1, ADR
le-prove-sono-entita-proprie-del-contesto-flows).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import TypedDict
from uuid import UUID, uuid4

from autotrading.domain.flows.asset_universe import AssetUniverse
from autotrading.domain.flows.classic_strategy_setup import ClassicStrategySetup
from autotrading.domain.flows.cycle_schedule import CycleSchedule
from autotrading.domain.flows.errors import (
    ClassicStrategyRequiredError,
    TrialCapitalNotPositiveError,
    TrialChangeNotApplicableError,
    TrialIntervalTooShortError,
    TrialPeriodEmptyError,
    TrialPeriodNotPastError,
    TrialPeriodTooLongError,
    TrialPeriodUnavailableError,
    TrialSlippageOutOfRangeError,
)
from autotrading.domain.flows.flow_configuration import FlowConfiguration, assets_of
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.model_cutoff import NO_NOTICE, CutoffNotice, ModelCutoff
from autotrading.domain.flows.selections import ModelSelection, SourceSelection
from autotrading.domain.flows.strategy_kind import StrategyKind
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.tenant_owned import TenantOwned

LONGEST_PERIOD = timedelta(days=180)
SHORTEST_INTERVAL = timedelta(minutes=60)
# The exchange keeps only the last 5000 hourly candles (ADR candele-orarie-e-funding-scaricati-una-volta-per-la-prova).
KEPT_HOURS = timedelta(hours=5000)
DEFAULT_SLIPPAGE_PERCENT = Decimal("0.1")
HIGHEST_SLIPPAGE_PERCENT = Decimal(100)


class TrialStatus(StrEnum):
    QUEUED = "in coda"
    RUNNING = "in esecuzione"
    COMPLETED = "conclusa"
    CANCELLED = "annullata"
    FAILED = "fallita"

    @property
    def open(self) -> bool:
        """Whether the trial may still simulate cycles: only such a trial is cancelled."""
        return self in {TrialStatus.QUEUED, TrialStatus.RUNNING}


@dataclass(frozen=True, slots=True, order=True)
class TrialId:
    value: UUID

    @classmethod
    def new(cls) -> TrialId:
        return cls(uuid4())


@dataclass(frozen=True, slots=True)
class TrialPeriod:
    """A past stretch of time, from its start included to its end excluded, at most 180 days (R4.2.2)."""

    since: datetime
    until: datetime

    def __post_init__(self) -> None:
        if self.since >= self.until:
            raise TrialPeriodEmptyError
        if self.until - self.since > LONGEST_PERIOD:
            raise TrialPeriodTooLongError(LONGEST_PERIOD.days)

    def check(self, now: datetime) -> None:
        """What depends on the instant: a period of the past whose hourly candles the exchange still keeps."""
        if self.until > now:
            raise TrialPeriodNotPastError
        if self.since < now - KEPT_HOURS:
            raise TrialPeriodUnavailableError


class _Traded(TypedDict):
    """What every trial changes of a configuration, applied together with its way of deciding: the configuration is
    checked as a whole.
    """

    assets: tuple[str, ...]
    asset_universe: AssetUniverse | None
    allocated_capital: Decimal


@dataclass(frozen=True, slots=True)
class TrialChanges:
    """What the trial changes of the saved version of the flow, only for the trial (R4.2.1): the assets; for a classic
    strategy the strategy, its parameters written as text and the preset they start from; for a flow that decides with
    the agent the model and the instructions. Nothing given keeps the saved version.
    """

    classic_strategy: str | None = None
    parameters: Mapping[str, str | None] = field(default_factory=lambda: frozendict({}))
    preset: str | None = None
    assets: tuple[str, ...] | None = None
    model: str | None = None
    instructions: str | None = None

    def classic(self, saved: FlowConfiguration) -> bool:
        """Whether the trial decides with a classic strategy; a change of the other way of deciding is refused."""
        classic = self.classic_strategy is not None or saved.assigned_classic_strategy is not None
        if classic and (self.model is not None or self.instructions is not None):
            reason = "modello e istruzioni si cambiano solo nelle prove dei flussi che decidono con un modello IA"
            raise TrialChangeNotApplicableError(reason)
        if not classic and (self.parameters or self.preset is not None):
            reason = "parametri e configurazioni predefinite si cambiano solo nelle prove delle strategie classiche"
            raise TrialChangeNotApplicableError(reason)
        return classic

    def setup(self, saved: FlowConfiguration) -> ClassicStrategySetup:
        """The classic strategy of a classic trial: the values written go over those saved, unless the strategy changes
        or a preset is chosen again.
        """
        current = saved.assigned_classic_strategy
        key = self.classic_strategy or saved.decider_strategy_key
        if key is None:
            raise ClassicStrategyRequiredError
        if current is None or current.strategy_key != key or self.preset is not None:
            return ClassicStrategySetup.of(key, self.parameters, self.preset)
        written = ClassicStrategySetup.of(key, self.parameters, current.preset)
        given = {parameter: written.values[parameter] for parameter in self.parameters}
        return ClassicStrategySetup(key, frozendict({**current.values, **given}), current.preset)

    def classic_configuration(
        self, saved: FlowConfiguration, sources: tuple[SourceSelection, ...], capital: Decimal
    ) -> FlowConfiguration:
        """The configuration a classic trial runs: the saved one with the changes, the virtual capital as allocated
        capital and the sources its strategy activates.
        """
        return replace(
            saved,
            **self._traded(saved, capital),
            strategy_kind=StrategyKind.CLASSIC,
            classic_strategy=self.setup(saved),
            model=None,
            sources=sources,
        )

    def discretionary_configuration(
        self, saved: FlowConfiguration, model: ModelSelection, capital: Decimal
    ) -> FlowConfiguration:
        """The configuration a trial with the agent runs: the saved one with the changes, its sources included."""
        instructions = saved.instructions if self.instructions is None else self.instructions.strip()
        return replace(
            saved,
            **self._traded(saved, capital),
            strategy_kind=StrategyKind.DISCRETIONARY,
            classic_strategy=None,
            model=model,
            instructions=instructions,
        )

    def _traded(self, saved: FlowConfiguration, capital: Decimal) -> _Traded:
        """The assets of the trial, a list given replacing the automatic universe, with the virtual capital."""
        universe = saved.asset_universe if self.assets is None else None
        assets = saved.assets if self.assets is None else assets_of(self.assets)
        return _Traded(assets=assets, asset_universe=universe, allocated_capital=capital)


@dataclass(frozen=True, slots=True)
class TrialTerms:
    """The virtual capital and the slippage the trial applies (R4.2.3)."""

    capital: Decimal
    slippage_percent: Decimal = DEFAULT_SLIPPAGE_PERCENT

    def __post_init__(self) -> None:
        if not self.capital.is_finite() or self.capital <= 0:
            raise TrialCapitalNotPositiveError
        slippage = self.slippage_percent
        if not slippage.is_finite() or not 0 < slippage < HIGHEST_SLIPPAGE_PERCENT:
            raise TrialSlippageOutOfRangeError


@dataclass(frozen=True, slots=True)
class TrialSubject:
    """The flow a trial is of, at the version saved when it was asked for."""

    flow_id: FlowId
    flow_name: str
    version: int


@dataclass(frozen=True, slots=True)
class Trial(TenantOwned):
    """One trial of a flow on the past: it touches no account and writes nothing of the flow (R4.2.1)."""

    id: TrialId
    tenant_id: TenantId
    subject: TrialSubject
    changes: TrialChanges
    period: TrialPeriod
    terms: TrialTerms
    cycle_minutes: int
    cycles_total: int
    requested_at: datetime
    status: TrialStatus = TrialStatus.QUEUED
    cycles_done: int = 0
    started_at: datetime | None = None
    finished_at: datetime | None = None
    failure: str | None = None
    notes: tuple[str, ...] = ()
    # The model the trial asks, with the cutoff the catalog declared when the trial was asked for; none for a classic
    # strategy (R4.2.5).
    model: str | None = None
    catalog_cutoff: date | None = None

    def cutoff(self, declared: Mapping[str, date]) -> ModelCutoff | None:
        """The cutoff of the model of the trial: the one of the catalog, otherwise the one the user declared."""
        if self.model is None:
            return None
        return ModelCutoff.of(self.catalog_cutoff, declared.get(self.model))

    def cutoff_notice(self, declared: Mapping[str, date]) -> CutoffNotice:
        """A classic strategy has no model to warn of."""
        if self.model is None:
            return NO_NOTICE
        return CutoffNotice.over(self.cutoff(declared), self.period.since)


def trial_schedule(configuration: FlowConfiguration, period: TrialPeriod) -> CycleSchedule:
    """The cycles of a trial: from the start of the period, every interval of the flow, on its start time if it has
    one (R1.1.9).
    """
    interval = configuration.cycle_interval.duration
    if interval < SHORTEST_INTERVAL:
        raise TrialIntervalTooShortError(int(SHORTEST_INTERVAL.total_seconds() // 60))
    return CycleSchedule(period.since, interval, configuration.cycle_start_time)


def trial_instants(schedule: CycleSchedule, period: TrialPeriod) -> tuple[datetime, ...]:
    """The planned instants within the period, its end excluded."""
    count = max((period.until - schedule.first + schedule.interval - timedelta.resolution) // schedule.interval, 0)
    return tuple(schedule.first + index * schedule.interval for index in range(count))


# The asset whose holding the trial is compared with (R4.2.1).
BENCHMARK_ASSET = "BTC"
