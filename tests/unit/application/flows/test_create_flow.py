import logging
from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

import pytest

from autotrading.application.flows.create_flow import (
    AssetUniverseRequest,
    ConsecutiveLossLimitRequest,
    CreateFlowCommand,
    CreateFlowUseCase,
    ExecutionRequest,
    FlowChecks,
    MemoryRequest,
    SourceRequest,
    StrategyRequest,
    TrailingStopRequest,
)
from autotrading.application.flows.errors import (
    AssetNotTradableError,
    FlowAccountNotFoundError,
    FlowExchangeUnavailableError,
    FlowNameInUseError,
    InvalidFlowSettingError,
)
from autotrading.application.flows.list_flows import ListFlowsUseCase
from autotrading.application.flows.read_free_capital import ReadFreeCapitalCommand, ReadFreeCapitalUseCase
from autotrading.domain.errors import AutotradingError
from autotrading.domain.flows.asset_universe import AssetUniverse
from autotrading.domain.flows.consecutive_loss_limit import ConsecutiveLossLimit, LossCountScope
from autotrading.domain.flows.cycle_start_time import CycleStartTime
from autotrading.domain.flows.errors import (
    CapitalAboveFreeCapitalError,
    ClassicStrategyRequiredError,
    CycleIntervalOutOfRangeError,
    CycleStartTimeIntervalError,
    FlowNameRequiredError,
    LimitWaitAboveCycleIntervalError,
    MaxLeverageRequiredError,
    ModelRequiredError,
    RuleBasedStrategyUnavailableError,
    StrongAndWeakBeyondAssetsError,
    UniverseSizeOutOfRangeError,
)
from autotrading.domain.flows.execution_mode import ExecutionMode
from autotrading.domain.flows.flow_memory import FlowMemory
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.free_capital import FreeCapital
from autotrading.domain.flows.minimum_confidence import MinimumConfidence
from autotrading.domain.flows.openings_resume import OpeningsResume
from autotrading.domain.flows.protection_defaults import ProtectionDefaults
from autotrading.domain.flows.strategy_kind import StrategyKind
from autotrading.domain.flows.trailing_stop import TrailingStop
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.flow_account import FakeFlowAccountAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.markets import FakeMarketsAdapter
from tests.fakes.model_settings import FakeModelSettingsAdapter
from tests.fakes.source_settings import FakeSourceSettingsAdapter
from tests.fakes.strategy_sources import FakeStrategySourcesAdapter
from tests.support.flows import a_configuration, a_flow
from tests.support.source_selections import a_source_request

MODEL = "openrouter/deepseek-chat"


class Flows:
    """The use cases of the flows of one tenant, on the fake adapters."""

    def __init__(self) -> None:
        self.tenant_id = TenantId.new()
        self.store = FlowStore()
        self.repository = InMemoryFlowRepositoryAdapter(self.store, self.tenant_id)
        self.accounts = FakeFlowAccountAdapter()
        self.account_id = uuid4()
        self.accounts.add(self.account_id, Decimal(1000))
        self.markets = FakeMarketsAdapter()
        self.models = FakeModelSettingsAdapter(MODEL)
        checks = FlowChecks(
            self.accounts.ports(),
            {"Hyperliquid": self.markets},
            self.models,
            FakeSourceSettingsAdapter("notizie"),
            FakeStrategySourcesAdapter(),
        )
        self.create = CreateFlowUseCase(self.tenant_id, self.repository, checks)

    def command(self, **changes: object) -> CreateFlowCommand:
        command = CreateFlowCommand(
            name="alfa",
            account_id=self.account_id,
            assets=("btc", "ETH"),
            model=MODEL,
            allocated_capital=Decimal(400),
            max_leverage=5,
            max_margin_exposure_percent=Decimal(10),
        )
        return replace(command, **changes)  # type: ignore[arg-type]  # each test names the fields it changes


@pytest.fixture
def flows() -> Flows:
    return Flows()


def test_a_valid_flow_is_saved_stopped_with_its_whole_configuration(flows: Flows) -> None:
    command = flows.command(
        sources=(a_source_request("notizie", 7, {"hours": 6}),), instructions="  prudente ", cycle_minutes=30
    )

    flow = flows.create.execute(command)

    assert flows.store.flows == [flow]
    assert (flow.tenant_id, flow.account_id, flow.name.value, flow.status) == (
        flows.tenant_id,
        flows.account_id,
        "alfa",
        FlowStatus.STOPPED,
    )
    configuration = flow.configuration
    assert (configuration.version, configuration.assets, configuration.cycle_interval.minutes) == (
        1,
        ("BTC", "ETH"),
        30,
    )
    assert configuration.assigned_model.name == MODEL
    assert [
        (source.name, adapter.name, adapter.weight, dict(adapter.parameters))
        for source in configuration.sources
        for adapter in source.adapters
    ] == [("notizie", "RSS", 7, {"hours": 6})]
    assert configuration.instructions == "prudente"
    assert (configuration.risk_limits.max_leverage, configuration.allocated_capital) == (5, Decimal(400))
    assert configuration.bring_to_minimum is False
    assert configuration.max_consecutive_failures is None


def test_the_overall_exposure_limits_are_saved(flows: Flows) -> None:
    command = flows.command(
        max_total_margin_exposure_percent=Decimal(30), max_total_value_exposure_percent=Decimal(150)
    )

    limits = flows.create.execute(command).configuration.risk_limits

    assert (limits.max_total_margin_exposure_percent, limits.max_total_value_exposure_percent) == (
        Decimal(30),
        Decimal(150),
    )


def test_the_maximum_of_consecutive_failed_cycles_is_saved(flows: Flows) -> None:
    flow = flows.create.execute(flows.command(max_consecutive_failures=3))

    assert flow.configuration.max_consecutive_failures == 3


def test_the_maximum_losses_and_the_resume_of_the_openings_are_saved(flows: Flows) -> None:
    command = flows.command(
        max_daily_loss_percent=Decimal(5), max_drawdown_percent=Decimal(10), openings_resume=OpeningsResume.NEXT_DAY
    )

    configuration = flows.create.execute(command).configuration

    assert (
        configuration.max_daily_loss_percent,
        configuration.max_drawdown_percent,
        configuration.openings_resume,
    ) == (Decimal(5), Decimal(10), OpeningsResume.NEXT_DAY)


def test_a_new_flow_has_no_maximum_loss_and_resumes_its_openings_by_hand(flows: Flows) -> None:
    configuration = flows.create.execute(flows.command()).configuration

    assert (
        configuration.max_daily_loss_percent,
        configuration.max_drawdown_percent,
        configuration.openings_resume,
    ) == (None, None, OpeningsResume.MANUAL)


def test_the_option_to_bring_an_opening_to_the_exchange_minimum_is_saved(flows: Flows) -> None:
    flow = flows.create.execute(flows.command(bring_to_minimum=True))

    assert flow.configuration.bring_to_minimum is True


def test_a_flow_created_without_protection_defaults_has_a_stop_loss_of_five_percent(flows: Flows) -> None:
    assert flows.create.execute(flows.command()).configuration.protection_defaults == ProtectionDefaults()


def test_the_protection_defaults_given_are_saved(flows: Flows) -> None:
    command = flows.command(default_stop_loss_percent=Decimal("2.5"), default_take_profit_percent=Decimal(8))

    flow = flows.create.execute(command)

    assert flow.configuration.protection_defaults == ProtectionDefaults(Decimal("2.5"), Decimal(8))


def test_a_flow_created_without_a_minimum_confidence_has_none(flows: Flows) -> None:
    assert flows.create.execute(flows.command()).configuration.minimum_confidence is None


def test_the_minimum_confidence_given_is_saved(flows: Flows) -> None:
    flow = flows.create.execute(flows.command(minimum_confidence=60))

    assert flow.configuration.minimum_confidence == MinimumConfidence(60)


def test_a_flow_created_without_the_memory_has_it_off_with_10_decisions_and_30_days(flows: Flows) -> None:
    assert flows.create.execute(flows.command()).configuration.memory == FlowMemory(False, 10, 30)


def test_the_memory_given_is_saved_with_the_defaults_for_the_parts_not_given(flows: Flows) -> None:
    flow = flows.create.execute(flows.command(memory=MemoryRequest(active=True, days=14)))

    assert flow.configuration.memory == FlowMemory(active=True, decisions=10, days=14)


def test_a_flow_created_without_the_new_parts_of_the_memory_cuts_at_160_and_remembers_no_update(flows: Flows) -> None:
    memory = flows.create.execute(flows.command(memory=MemoryRequest(active=True))).configuration.memory

    assert (memory.text_length, memory.all_decisions) == (160, False)


def test_a_flow_created_with_the_length_taken_away_keeps_the_motive_whole(flows: Flows) -> None:
    flow = flows.create.execute(flows.command(memory=MemoryRequest(unlimited_text_length=True, all_decisions=True)))

    assert flow.configuration.memory == FlowMemory(text_length=None, all_decisions=True)


def test_the_creation_is_logged_with_the_flow_and_nothing_of_its_configuration(
    flows: Flows, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="autotrading.flows"):
        flow = flows.create.execute(flows.command())

    assert [(record.getMessage(), getattr(record, "flow_id", None)) for record in caplog.records] == [
        ("flusso creato", str(flow.id.value))
    ]


def test_the_model_parameters_reach_the_model_settings(flows: Flows) -> None:
    flow = flows.create.execute(flows.command(model_parameters={"temperature": "0.5"}))

    assert flow.configuration.assigned_model.parameters == {"temperature": "0.5"}
    assert flows.models.asked == [MODEL]


@pytest.mark.parametrize(
    ("changes", "error", "reason"),
    [
        ({"name": " "}, FlowNameRequiredError, "nome del flusso obbligatorio"),
        ({"cycle_minutes": 0}, CycleIntervalOutOfRangeError, "intervallo di ciclo fuori da 1-1440 minuti"),
        ({"model": "openai/inesistente"}, InvalidFlowSettingError, "modello non disponibile: openai/inesistente"),
        ({"sources": (SourceRequest("oroscopo"),)}, InvalidFlowSettingError, "fonte non disponibile: oroscopo"),
        ({"max_leverage": None}, MaxLeverageRequiredError, "la leva massima è obbligatoria"),
        ({"assets": ("BTC", "XYZ", "ABC")}, AssetNotTradableError, "asset non negoziabile sull'exchange: XYZ, ABC"),
        ({"account_id": uuid4()}, FlowAccountNotFoundError, "conto non trovato"),
        (
            {"allocated_capital": Decimal("1000.01")},
            CapitalAboveFreeCapitalError,
            "capitale allocato oltre il capitale libero: 1000 USDC",
        ),
    ],
)
def test_an_invalid_configuration_is_refused_whole_with_the_reason(
    flows: Flows, changes: dict[str, object], error: type[AutotradingError], reason: str
) -> None:
    with pytest.raises(error) as raised:
        flows.create.execute(flows.command(**changes))

    assert str(raised.value) == reason
    assert flows.store.flows == []


def test_the_name_is_checked_before_the_configuration(flows: Flows) -> None:
    flows.create.execute(flows.command())

    with pytest.raises(FlowNameInUseError, match=r"^nome già usato da un altro flusso$"):
        flows.create.execute(flows.command(model="openai/inesistente"))

    assert flows.models.asked == [MODEL]


def test_the_name_of_an_archived_flow_can_be_used_again(flows: Flows) -> None:
    flows.store.flows.append(a_flow(flows.tenant_id, status=FlowStatus.ARCHIVED, account_id=flows.account_id))

    flows.create.execute(flows.command())

    assert [flow.status for flow in flows.store.flows] == [FlowStatus.ARCHIVED, FlowStatus.STOPPED]


def test_the_assets_are_tradable_only_on_an_exchange_with_markets(flows: Flows) -> None:
    flows.accounts.add(flows.account_id, Decimal(1000), exchange="Altro")

    with pytest.raises(AssetNotTradableError, match=r"^asset non negoziabile sull'exchange: BTC, ETH$"):
        flows.create.execute(flows.command())


def test_an_exchange_out_of_reach_refuses_the_creation(flows: Flows) -> None:
    flows.markets.reachable = False

    with pytest.raises(FlowExchangeUnavailableError, match=r"^exchange non raggiungibile, riprovare$"):
        flows.create.execute(flows.command())


def test_the_capital_of_the_other_flows_of_the_account_is_not_free(flows: Flows) -> None:
    flows.create.execute(flows.command(name="beta", assets=("SOL",), allocated_capital=Decimal(600)))
    other_account = a_flow(flows.tenant_id, name="gamma", configuration=a_configuration(allocated_capital=Decimal(900)))
    flows.store.flows.append(other_account)

    flows.create.execute(flows.command(assets=("BTC",), allocated_capital=Decimal(400)))

    with pytest.raises(CapitalAboveFreeCapitalError, match=r"^capitale allocato oltre il capitale libero: 0 USDC$"):
        flows.create.execute(flows.command(name="delta", assets=("ETH",), allocated_capital=Decimal("0.01")))


def test_the_free_capital_of_an_account_is_its_balance_less_its_flows(flows: Flows) -> None:
    flows.create.execute(flows.command(allocated_capital=Decimal(400)))
    flows.store.flows.append(a_flow(flows.tenant_id, name="altro", configuration=a_configuration()))

    free = ReadFreeCapitalUseCase(flows.repository, flows.accounts.ports()).execute(
        ReadFreeCapitalCommand(flows.account_id)
    )

    assert free == FreeCapital(Decimal(600), "USDC", Decimal(400), Decimal(400))


def test_the_free_capital_of_an_unknown_account_is_not_found(flows: Flows) -> None:
    with pytest.raises(FlowAccountNotFoundError):
        ReadFreeCapitalUseCase(flows.repository, flows.accounts.ports()).execute(ReadFreeCapitalCommand(uuid4()))


def test_the_flows_are_listed_by_name(flows: Flows) -> None:
    for name in ("gamma", "alfa", "beta"):
        flows.store.flows.append(a_flow(flows.tenant_id, name=name))

    assert [flow.name.value for flow in ListFlowsUseCase(flows.repository).execute()] == ["alfa", "beta", "gamma"]


@pytest.mark.parametrize(
    "memory",
    [FlowMemory(), FlowMemory(active=True, decisions=3, days=7, text_length=None, all_decisions=True)],
)
def test_a_memory_given_whole_comes_back_as_it_was(memory: FlowMemory) -> None:
    assert MemoryRequest.of(memory).applied_to(FlowMemory(active=True, text_length=40)) == memory


# R5.5.1, ADR impostazioni-dello-stop-che-segue-il-prezzo: what a request changes of the stop that follows the price.
IN_FORCE = TrailingStop(Decimal(2), Decimal(3), Decimal("1.5"), max_profit_in_context=True)


def test_the_parts_of_the_stop_that_follows_the_price_not_given_keep_their_value() -> None:
    assert TrailingStopRequest().applied_to(IN_FORCE) == IN_FORCE


def test_the_parts_of_the_stop_that_follows_the_price_given_replace_those_in_force() -> None:
    request = TrailingStopRequest(Decimal(4), Decimal(5), Decimal("2.5"), max_profit_in_context=False)

    assert request.applied_to(IN_FORCE) == TrailingStop(Decimal(4), Decimal(5), Decimal("2.5"))


@pytest.mark.parametrize(
    ("request_given", "expected"),
    [
        (TrailingStopRequest(remove_activation=True), replace(IN_FORCE, activation_percent=None)),
        (TrailingStopRequest(remove_breakeven=True), replace(IN_FORCE, breakeven_percent=None)),
        (
            TrailingStopRequest(remove_distance=True, remove_activation=True),
            replace(IN_FORCE, distance_percent=None, activation_percent=None),
        ),
    ],
)
def test_a_remove_flag_takes_the_part_of_the_stop_that_follows_the_price_away(
    request_given: TrailingStopRequest, expected: TrailingStop
) -> None:
    assert request_given.applied_to(IN_FORCE) == expected


def test_a_remove_flag_prevails_over_a_value_given_with_it() -> None:
    request = TrailingStopRequest(
        distance_percent=Decimal(4),
        activation_percent=Decimal(5),
        breakeven_percent=Decimal(6),
        remove_distance=True,
        remove_activation=True,
        remove_breakeven=True,
    )

    assert request.applied_to(IN_FORCE) == TrailingStop(max_profit_in_context=True)


def test_the_option_of_the_largest_profit_not_given_keeps_its_value() -> None:
    request = TrailingStopRequest(distance_percent=Decimal(4))

    assert request.applied_to(IN_FORCE).max_profit_in_context is True
    assert request.applied_to(TrailingStop()).max_profit_in_context is False


# R5.5.2, ADR limite-di-perdite-consecutive-del-flusso: what a request changes of the limit of consecutive losses.
LIMIT_IN_FORCE = ConsecutiveLossLimit(2, 24, 120, LossCountScope.ASSET)


def test_a_new_flow_has_no_limit_of_consecutive_losses_unless_given(flows: Flows) -> None:
    assert flows.create.execute(flows.command()).configuration.consecutive_loss_limit is None


def test_a_new_flow_saves_the_limit_of_consecutive_losses_given(flows: Flows) -> None:
    command = flows.command(consecutive_loss_limit=ConsecutiveLossLimitRequest(3, 12, 60, "flusso"))

    limit = flows.create.execute(command).configuration.consecutive_loss_limit

    assert limit == ConsecutiveLossLimit(3, 12, 60, LossCountScope.FLOW)


def test_the_limit_of_consecutive_losses_not_given_keeps_the_one_in_force() -> None:
    assert ConsecutiveLossLimitRequest().applied_to(LIMIT_IN_FORCE) == LIMIT_IN_FORCE
    assert ConsecutiveLossLimitRequest().applied_to(None) is None


def test_the_limit_of_consecutive_losses_given_replaces_the_one_in_force_whole() -> None:
    request = ConsecutiveLossLimitRequest(4, 6, 30)

    assert request.applied_to(LIMIT_IN_FORCE) == ConsecutiveLossLimit(4, 6, 30, LossCountScope.ASSET)


def test_the_remove_flag_takes_the_limit_of_consecutive_losses_away_even_with_parts_given() -> None:
    assert ConsecutiveLossLimitRequest(4, 6, 30, remove_limit=True).applied_to(LIMIT_IN_FORCE) is None


@pytest.mark.parametrize("limit", [None, ConsecutiveLossLimit(3, 12, 60, LossCountScope.FLOW)])
def test_a_limit_of_consecutive_losses_given_whole_comes_back_as_it_was(limit: ConsecutiveLossLimit | None) -> None:
    assert ConsecutiveLossLimitRequest.of(limit).applied_to(LIMIT_IN_FORCE if limit else None) == limit


def test_a_new_flow_shows_its_agent_the_flow_alone_unless_asked() -> None:
    # R5.5.5, ADR esposizione-degli-altri-flussi-nel-contesto-dell-agente.
    flows = Flows()

    plain = flows.create.execute(flows.command()).configuration
    shown = flows.create.execute(flows.command(name="beta", assets=("SOL",), account_exposure_for_agent=True))

    assert plain.account_exposure_for_agent is False
    assert shown.configuration.account_exposure_for_agent is True


def test_a_new_flow_gives_its_agent_no_fees_unless_asked() -> None:
    # R5.5.6, ADR costo-di-andata-e-ritorno-nel-contesto-dell-agente.
    flows = Flows()

    plain = flows.create.execute(flows.command()).configuration
    shown = flows.create.execute(flows.command(name="beta", assets=("SOL",), fees_for_agent=True))

    assert plain.fees_for_agent is False
    assert shown.configuration.fees_for_agent is True


def test_a_new_flow_has_the_partial_close_off_unless_asked() -> None:
    # R5.4.1, ADR chiusura-parziale-in-percentuale.
    flows = Flows()

    plain = flows.create.execute(flows.command()).configuration
    partial = flows.create.execute(flows.command(name="beta", assets=("SOL",), partial_close=True))

    assert plain.partial_close is False
    assert partial.configuration.partial_close is True


def test_a_new_flow_goes_at_market_without_a_wait_unless_asked() -> None:
    # R1.5.6, ADR esecuzione-a-limite-nella-configurazione-del-flusso.
    flows = Flows()

    plain = flows.create.execute(flows.command()).configuration
    ignored = flows.create.execute(
        flows.command(name="beta", assets=("SOL",), execution=ExecutionRequest(limit_wait_minutes=30))
    ).configuration

    assert (plain.execution, plain.limit_wait_minutes) == (ExecutionMode.MARKET, None)
    assert (ignored.execution, ignored.limit_wait_minutes) == (ExecutionMode.MARKET, None)


@pytest.mark.parametrize(("cycle_minutes", "given", "wait"), [(1440, None, 240), (60, None, 60), (1440, 30, 30)])
def test_a_new_flow_at_limit_takes_the_wait_given_or_the_default_within_its_cycle(
    cycle_minutes: int, given: int | None, wait: int
) -> None:
    flows = Flows()
    command = flows.command(cycle_minutes=cycle_minutes, execution=ExecutionRequest(ExecutionMode.LIMIT, given))

    configuration = flows.create.execute(command).configuration

    assert (configuration.execution, configuration.limit_wait_minutes) == (ExecutionMode.LIMIT, wait)


def test_a_new_flow_with_a_wait_longer_than_its_cycle_is_refused_and_not_saved() -> None:
    flows = Flows()
    command = flows.command(cycle_minutes=60, execution=ExecutionRequest(ExecutionMode.LIMIT, 61))

    with pytest.raises(LimitWaitAboveCycleIntervalError, match=r": 60 minuti$"):
        flows.create.execute(command)

    assert flows.repository.list() == []


def test_a_new_flow_starts_its_cycles_at_the_start_time_given_or_from_its_start_without_one() -> None:
    # R1.1.9, ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca.
    flows = Flows()

    plain = flows.create.execute(flows.command()).configuration
    fixed = flows.create.execute(
        flows.command(name="beta", assets=("SOL",), cycle_minutes=240, cycle_start_time="00:00")
    ).configuration

    assert plain.cycle_start_time is None
    assert fixed.cycle_start_time == CycleStartTime(0, 0)


def test_a_new_flow_with_a_start_time_and_an_interval_that_does_not_divide_a_day_is_refused_and_not_saved() -> None:
    flows = Flows()

    with pytest.raises(CycleStartTimeIntervalError):
        flows.create.execute(flows.command(cycle_minutes=50, cycle_start_time="00:00"))

    assert flows.repository.list() == []


def test_a_new_flow_with_the_universe_chooses_its_assets_at_the_first_cycle() -> None:
    # R7.2.4, ADR universo-automatico-degli-asset-per-volume: a list given with the universe is not taken.
    flows = Flows()

    created = flows.create.execute(
        flows.command(name="beta", asset_universe=AssetUniverseRequest(active=True, size=10))
    ).configuration

    assert created.asset_universe == AssetUniverse(10, 30, 90)
    assert created.assets == ()


def test_a_new_flow_with_the_list_has_no_universe() -> None:
    flows = Flows()

    assert flows.create.execute(flows.command()).configuration.asset_universe is None


def test_a_new_flow_with_a_universe_out_of_range_is_refused_and_not_saved() -> None:
    flows = Flows()

    with pytest.raises(UniverseSizeOutOfRangeError, match="numero di asset da 1 a 100"):
        flows.create.execute(flows.command(asset_universe=AssetUniverseRequest(size=150)))

    assert flows.repository.list() == []


# R7.1.1: how the flow decides.
CLASSIC = StrategyRequest("classica", "forza_relativa", {"forti": "1", "deboli": "1"})


def test_a_creation_without_a_kind_is_discretionary(flows: Flows) -> None:
    configuration = flows.create.execute(flows.command()).configuration

    assert configuration.strategy_kind is StrategyKind.DISCRETIONARY
    assert configuration.assigned_classic_strategy is None


def test_a_classic_flow_has_no_model_and_the_sources_of_its_strategy(flows: Flows) -> None:
    configuration = flows.create.execute(flows.command(model=None, strategy=CLASSIC)).configuration

    assert configuration.strategy_kind is StrategyKind.CLASSIC
    assert configuration.model is None
    strategy = configuration.assigned_classic_strategy
    assert strategy is not None
    assert (strategy.strategy_key, strategy.value_of("forti")) == ("forza_relativa", Decimal(1))
    assert [source.name for source in configuration.sources] == ["indicatori"]
    assert configuration.decider == "Forza relativa"


def test_a_classic_flow_without_its_strategy_is_refused(flows: Flows) -> None:
    with pytest.raises(ClassicStrategyRequiredError):
        flows.create.execute(flows.command(strategy=StrategyRequest("classica")))


def test_a_discretionary_flow_without_a_model_is_refused(flows: Flows) -> None:
    with pytest.raises(ModelRequiredError):
        flows.create.execute(flows.command(model=" "))


def test_a_strategy_beyond_the_assets_of_the_flow_is_refused(flows: Flows) -> None:
    with pytest.raises(StrongAndWeakBeyondAssetsError):
        flows.create.execute(flows.command(strategy=StrategyRequest("classica", "forza_relativa")))


def test_the_rules_of_the_user_are_not_available_yet(flows: Flows) -> None:
    with pytest.raises(RuleBasedStrategyUnavailableError):
        flows.create.execute(flows.command(strategy=StrategyRequest("a_regole")))


def test_a_change_of_the_same_strategy_writes_the_values_over_those_in_force() -> None:
    current = CLASSIC.setup()

    changed = StrategyRequest("classica", parameters={"deboli": "0"}).setup(current)

    assert changed is not None
    assert (changed.value_of("forti"), changed.value_of("deboli")) == (Decimal(1), Decimal(0))


def test_a_preset_chosen_again_starts_the_values_from_it() -> None:
    current = CLASSIC.setup()

    changed = StrategyRequest("classica", "forza_relativa", preset="14 giorni, 34 asset, 5 contro 5").setup(current)

    assert changed is not None
    assert changed.value_of("forti") == Decimal(5)
