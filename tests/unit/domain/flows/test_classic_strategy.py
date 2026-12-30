"""The classic strategies of the catalog: parameters, presets, setup of a flow and warnings (R7.1.1)."""

from decimal import Decimal

import pytest

from autotrading.domain.flows.classic_strategy import LONGEST_HOURLY_CHANGE, OpeningPlan, PriceChange
from autotrading.domain.flows.classic_strategy_setup import (
    ClassicStrategySetup,
    ExposureCaps,
    ParameterDifference,
    risk_warnings,
)
from autotrading.domain.flows.errors import (
    StrategyParameterOutOfRangeError,
    StrongAndWeakBeyondAssetsError,
    UnknownClassicStrategyError,
    UnknownStrategyKindError,
    UnknownStrategyParameterError,
    UnknownStrategyPresetError,
)
from autotrading.domain.flows.flow_setting import FlowSetting
from autotrading.domain.flows.relative_strength import PARAMETERS, RelativeStrength
from autotrading.domain.flows.risk_limits import RiskLimits
from autotrading.domain.flows.strategy_catalog import CLASSIC_STRATEGIES, classic_strategy_of
from autotrading.domain.flows.strategy_kind import StrategyKind
from autotrading.domain.flows.strategy_parameter import (
    ParameterKind,
    StrategyParameter,
    readable_value,
    value_text,
    values_text,
    written_parameters,
)
from autotrading.domain.sources.regime_data import CHANGE_HOURS

RELATIVE_STRENGTH = "forza_relativa"
PRESET = "14 giorni, 34 asset, 5 contro 5"
WHOLE = StrategyParameter(
    "forti", "Forti", "Classifica", "info", ParameterKind.WHOLE, Decimal(5), Decimal(0), Decimal(20)
)
PERCENT = StrategyParameter(
    "quota", "Quota", "Posizioni", "info", ParameterKind.PERCENT, Decimal(6), Decimal("0.5"), Decimal(50)
)
CHOICE = StrategyParameter(
    "valore", "Valore", "Classifica", "info", ParameterKind.CHOICE, "variazione", choices=("variazione",)
)
BY_LEVERAGE = StrategyParameter("leva", "Leva", "Posizioni", "info", ParameterKind.WHOLE, Decimal(2), Decimal(1))
OPTIONAL = StrategyParameter(
    "take_profit", "TP", "Posizioni", "info", ParameterKind.PERCENT, None, Decimal(1), Decimal(500), optional=True
)


def setup(**given: str | None) -> ClassicStrategySetup:
    return ClassicStrategySetup.of(RELATIVE_STRENGTH, given, None)


class TestStrategyKind:
    def test_a_flow_without_a_kind_is_discretionary(self) -> None:
        assert StrategyKind.named(None) is StrategyKind.DISCRETIONARY

    def test_a_kind_by_its_name(self) -> None:
        assert StrategyKind.named("classica") is StrategyKind.CLASSIC

    def test_an_unknown_kind_is_refused_naming_the_kinds(self) -> None:
        with pytest.raises(UnknownStrategyKindError, match='"altro" non valido: scegliere tra discrezionale'):
            StrategyKind.named("altro")

    @pytest.mark.parametrize(
        ("kind", "label"),
        [
            (StrategyKind.DISCRETIONARY, "Discrezionale"),
            (StrategyKind.CLASSIC, "Classica"),
            (StrategyKind.RULE_BASED, "A regole"),
        ],
    )
    def test_every_kind_has_its_label(self, kind: StrategyKind, label: str) -> None:
        assert kind.label == label


class TestStrategyParameter:
    def test_says_the_values_admitted_as_the_panel_shows_them(self) -> None:
        assert WHOLE.allowed(3) == "da 0 a 20"
        assert PERCENT.allowed(3) == "da 0,5% a 50%"
        assert CHOICE.allowed(3) == "uno tra: variazione"
        assert OPTIONAL.allowed(3) == "vuoto o da 1% a 500%"

    def test_bounds_the_leverage_by_the_maximum_leverage_of_the_flow(self) -> None:
        assert BY_LEVERAGE.allowed(3) == "da 1 a 3"
        assert BY_LEVERAGE.catalog_allowed == "da 1 alla leva massima del flusso"
        assert WHOLE.catalog_allowed == "da 0 a 20"
        assert CHOICE.catalog_allowed == "uno tra: variazione"

    @pytest.mark.parametrize(
        ("parameter", "text", "value"),
        [
            (WHOLE, " 4 ", Decimal(4)),
            (PERCENT, "6,5", Decimal("6.5")),
            (PERCENT, "molto", "molto"),
            (CHOICE, "variazione", "variazione"),
            (OPTIONAL, " ", None),
            (OPTIONAL, None, None),
        ],
    )
    def test_reads_the_value_written_as_text(
        self, parameter: StrategyParameter, text: str | None, value: Decimal | str | None
    ) -> None:
        assert parameter.parsed(text) == value

    @pytest.mark.parametrize(
        ("parameter", "value"),
        [
            (WHOLE, Decimal(0)),
            (WHOLE, Decimal(20)),
            (PERCENT, Decimal("0.5")),
            (CHOICE, "variazione"),
            (OPTIONAL, None),
            (BY_LEVERAGE, Decimal(3)),
        ],
    )
    def test_admits_a_value_within_its_range(self, parameter: StrategyParameter, value: Decimal | str | None) -> None:
        assert parameter.refusal(value, 3) is None

    @pytest.mark.parametrize(
        ("parameter", "value"),
        [
            (WHOLE, Decimal(21)),
            (WHOLE, Decimal(-1)),
            (WHOLE, Decimal("2.5")),
            (WHOLE, None),
            (WHOLE, "cinque"),
            (WHOLE, Decimal("Infinity")),
            (CHOICE, "altro"),
            (CHOICE, Decimal(1)),
            (BY_LEVERAGE, Decimal(4)),
        ],
    )
    def test_refuses_a_value_outside_what_it_admits(
        self, parameter: StrategyParameter, value: Decimal | str | None
    ) -> None:
        refusal = parameter.refusal(value, 3)

        assert isinstance(refusal, StrategyParameterOutOfRangeError)
        assert refusal.parameter == parameter.key
        assert str(refusal) == parameter.allowed(3)

    def test_a_refusal_names_the_field_of_the_parameter(self) -> None:
        refusal = StrategyParameterOutOfRangeError("forti", "da 0 a 20")

        assert refusal.details == {"field": "strategy_parameters.forti"}
        assert refusal.setting is FlowSetting.STRATEGY_PARAMETERS

    def test_writes_a_value_as_the_api_carries_it(self) -> None:
        assert value_text(Decimal("6.50")) == "6.5"
        assert value_text(Decimal("1E+1")) == "10"
        assert value_text("variazione") == "variazione"
        assert value_text(None) is None

    def test_writes_the_values_of_a_strategy_each_by_its_parameter(self) -> None:
        values: dict[str, Decimal | str | None] = {"forti": Decimal("5.0"), "valore": "variazione", "dato_minimo": None}

        assert values_text(values) == {"forti": "5", "valore": "variazione", "dato_minimo": None}

    def test_reads_the_parameters_a_request_writes_as_text(self) -> None:
        written = written_parameters({"forti": Decimal(4), "valore": "variazione", "dato_minimo": None})

        assert written == {"forti": "4", "valore": "variazione", "dato_minimo": None}

    def test_writes_a_value_as_the_user_reads_it(self) -> None:
        assert readable_value(Decimal("6.5")) == "6,5"
        assert readable_value("variazione") == "variazione"
        assert readable_value(None) == "vuoto"


class TestPriceChange:
    def test_reads_the_change_in_hours_up_to_the_longest_the_indicators_give(self) -> None:
        change = PriceChange(336)

        assert not change.in_days
        assert change.value_name == "tendenza.variazione_336h"

    def test_reads_the_change_on_whole_days_beyond_it(self) -> None:
        change = PriceChange(2160)

        assert change.in_days
        assert change.days == 90
        assert change.value_name == "tendenza.variazione_90g"

    def test_the_longest_change_in_hours_is_the_maximum_of_the_indicators(self) -> None:
        assert CHANGE_HOURS.maximum == LONGEST_HOURLY_CHANGE


class TestCatalog:
    def test_offers_the_relative_strength_and_the_low_volatility(self) -> None:
        assert [strategy.key for strategy in CLASSIC_STRATEGIES] == [RELATIVE_STRENGTH, "bassa_volatilita"]
        assert isinstance(classic_strategy_of(RELATIVE_STRENGTH), RelativeStrength)

    def test_refuses_a_strategy_it_does_not_have(self) -> None:
        with pytest.raises(UnknownClassicStrategyError, match='"altra" non è nel catalogo'):
            classic_strategy_of("altra")

    def test_a_strategy_finds_its_parameters_and_presets(self) -> None:
        strategy = classic_strategy_of(RELATIVE_STRENGTH)

        assert strategy.parameter("forti") is not None
        assert strategy.parameter("altro") is None
        assert strategy.preset(PRESET).values == strategy.defaults

    def test_refuses_a_preset_the_strategy_does_not_have(self) -> None:
        with pytest.raises(UnknownStrategyPresetError, match='"altra" non esiste'):
            classic_strategy_of(RELATIVE_STRENGTH).preset("altra")


class TestClassicStrategySetup:
    def test_starts_from_the_defaults_with_the_values_written_over_them(self) -> None:
        configured = setup(forti="4", quota="6,5")

        assert configured.value_of("forti") == Decimal(4)
        assert configured.value_of("quota") == Decimal("6.5")
        assert configured.value_of("deboli") == Decimal(5)
        assert configured.name == "Forza relativa"

    def test_starts_from_the_preset_chosen(self) -> None:
        configured = ClassicStrategySetup.of(RELATIVE_STRENGTH, {}, PRESET)

        assert configured.preset == PRESET
        assert not configured.modified

    def test_is_modified_when_its_values_differ_from_its_preset(self) -> None:
        assert ClassicStrategySetup.of(RELATIVE_STRENGTH, {"forti": "4"}, PRESET).modified
        assert not setup(forti="4").modified

    def test_refuses_a_parameter_the_strategy_does_not_have(self) -> None:
        with pytest.raises(UnknownStrategyParameterError) as refused:
            setup(altro="1")

        assert refused.value.details == {"field": "strategy_parameters.altro"}

    def test_raises_the_first_value_out_of_range(self) -> None:
        with pytest.raises(StrategyParameterOutOfRangeError, match="da 0 a 20"):
            setup(forti="25").check(30, 3)

    def test_refuses_more_strong_and_weak_than_assets(self) -> None:
        with pytest.raises(StrongAndWeakBeyondAssetsError, match="forti più deboli non superano"):
            setup().check(6, 3)

    def test_a_draft_without_assets_has_none_to_count(self) -> None:
        setup().check(0, 3)

    def test_takes_stop_loss_take_profit_and_sources_from_the_strategy(self) -> None:
        configured = setup(take_profit="40")

        assert configured.stop_loss_percent == Decimal(25)
        assert configured.take_profit_percent == Decimal(40)
        assert setup().take_profit_percent is None
        assert [source.name for source in configured.sources] == ["indicatori"]

    def test_lists_the_parameters_that_changed_by_their_label(self) -> None:
        assert setup(forti="4", take_profit="10").differences(setup()) == (
            ParameterDifference("forti", "5", "4"),
            ParameterDifference("take profit", "vuoto", "10"),
        )

    def test_has_no_parameter_differences_with_another_strategy(self) -> None:
        other = ClassicStrategySetup("altra")

        assert setup().differences(other) == ()

    def test_warns_of_each_limit_below_what_the_strategy_opens(self) -> None:
        caps = ExposureCaps(Decimal(5), Decimal(10), Decimal(50), Decimal(100))

        assert setup().warnings(caps) == (
            "una posizione da 6% di margine supera il massimo per operazione del 5%: ogni apertura verrebbe ridotta",
            "una posizione da 6% di margine con leva 2 vale 12%, il massimo per operazione è 10%: ogni apertura "
            "verrebbe ridotta",
            "10 posizioni da 6% di margine fanno 60%, il massimo complessivo è 50%: le ultime aperture verrebbero "
            "ridotte",
            "10 posizioni da 12% di valore fanno 120%, il massimo complessivo è 100%: le ultime aperture verrebbero "
            "ridotte",
        )

    def test_warns_of_nothing_within_the_limits(self) -> None:
        assert risk_warnings(OpeningPlan(2, Decimal(5), Decimal(2)), ExposureCaps(Decimal(5), Decimal(10))) == ()

    def test_reads_the_caps_of_the_risk_limits_of_the_flow(self) -> None:
        limits = RiskLimits(3, Decimal(10), max_total_margin_exposure_percent=Decimal(50))

        assert ExposureCaps.of(limits) == ExposureCaps(Decimal(10), None, Decimal(50), None)

    def test_every_parameter_has_its_group_and_info(self) -> None:
        assert {parameter.group for parameter in PARAMETERS} == {"Classifica", "Posizioni"}
        assert all(parameter.info for parameter in PARAMETERS)
