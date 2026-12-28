"""The scenarios of R7.2.5 that the worker realizes: the relative strength decides the cycle of the flow on the change
of the price of its assets, without a model (ADR tipo-di-strategia-e-forza-relativa-deterministica).
"""

from dataclasses import dataclass, field
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.domain.orders.protection_kind import ProtectionKind
from tests.support.classic_strategy_flows import (
    CHANGE,
    REFERENCE_PRICE,
    RELATIVE_STRENGTH_FLOW,
    SIDES,
    ClassicStrategyFlows,
    background_parameters,
    quoted_names,
)
from tests.support.flow_cycles import FlowCycles
from tests.support.steps import quoted

scenarios(
    "E7-tipi-di-strategia-e-catena-decisionale/F7.2-strategie-classiche/R7.2.5-forza-relativa/worker/R7.2.5-forza-relativa.feature"
)

FLOW = "beta"


@pytest.fixture
def flow_cycles() -> FlowCycles:
    return FlowCycles()


@pytest.fixture
def classic(flow_cycles: FlowCycles) -> ClassicStrategyFlows:
    return ClassicStrategyFlows(flow_cycles)


@dataclass
class Planned:
    """The flow of the background as its first step describes it: it exists once its assets are known, since the
    strategy is checked against them."""

    user: str = ""
    capital: Decimal = Decimal(0)
    parameters: dict[str, str | None] = field(default_factory=dict)


@pytest.fixture
def planned() -> Planned:
    return Planned()


# Given


@given(parsers.re(RELATIVE_STRENGTH_FLOW))
def flow_with_relative_strength(  # noqa: PLR0917 - one argument per value of the step
    planned: Planned,
    user: str,
    flow: str,
    capital: str,
    strong: str,
    weak: str,
    quota: str,
    leverage: str,
    stop: str,
) -> None:
    assert flow == FLOW
    planned.user, planned.capital = user, Decimal(capital)
    planned.parameters = background_parameters(strong, weak, quota, leverage, stop)


@given(parsers.re(r'^che "(?P<flow>[^"]+)" ha gli asset (?P<assets>.+) senza posizioni$'))
def flow_assets(classic: ClassicStrategyFlows, planned: Planned, flow: str, assets: str) -> None:
    classic.add(planned.user, flow, quoted_names(assets), planned.parameters)
    classic.set_capital(flow, planned.capital)


@given(parsers.re(r"^che le variazioni a 336 ore sono (?P<changes>.+)$"))
def changes_over_the_period(classic: ClassicStrategyFlows, changes: str) -> None:
    for match in CHANGE.finditer(changes):
        classic.set_change(match["asset"], Decimal(match["change"]))


@given(quoted('che "{flow}" ha un {side} aperto su "{asset}"'))
@given(quoted('che "{flow}" ha uno {side} aperto su "{asset}"'))
def open_position(classic: ClassicStrategyFlows, flow: str, side: str, asset: str) -> None:
    classic.hold(flow, asset, SIDES[side])


@given(parsers.re(r'^che "(?P<flow>[^"]+)" ha fascia di uscita (?P<band>\d+) e un long aperto su "(?P<asset>[^"]+)"$'))
def exit_band_and_long(classic: ClassicStrategyFlows, flow: str, band: str, asset: str) -> None:
    classic.change(flow, fascia_uscita=band)
    classic.hold(flow, asset, SIDES["long"])


@given(parsers.re(r'^che "(?P<flow>[^"]+)" ha (?P<weak>\d+) deboli$'))
def weak_count(classic: ClassicStrategyFlows, flow: str, weak: str) -> None:
    classic.change(flow, deboli=weak)


@given(parsers.re(r'^che "(?P<first>[^"]+)" e "(?P<second>[^"]+)" hanno entrambi variazione (?P<change>[+-]?\d+)%$'))
def same_change(classic: ClassicStrategyFlows, first: str, second: str, change: str) -> None:
    classic.set_change(first, Decimal(change))
    classic.set_change(second, Decimal(change))


@given(
    parsers.re(
        r'^che "(?P<flow>[^"]+)" ha un long aperto su "(?P<asset>[^"]+)" e la variazione di "(?P=asset)" non è '
        r"disponibile$"
    )
)
def long_without_change(classic: ClassicStrategyFlows, flow: str, asset: str) -> None:
    classic.hold(flow, asset, SIDES["long"])
    classic.set_change(asset, None)


@given(parsers.re(r"^che la variazione manca per (?P<missing>\d+) dei (?P<count>\d+) asset$"))
def change_missing(classic: ClassicStrategyFlows, missing: str, count: str) -> None:
    assets = classic.flow_cycles.flow(FLOW).configuration.assets
    assert len(assets) == int(count)
    for asset in assets[: int(missing)]:
        classic.set_change(asset, None)


# When


@when(quoted('"{flow}" esegue un ciclo'))
def run_cycle(classic: ClassicStrategyFlows, flow: str) -> None:
    classic.run(flow)


# Then


@then(
    parsers.re(
        r'^"(?P<flow>[^"]+)" apre long su (?P<longs>.+) e short su (?P<shorts>.+), ciascuno con margine '
        r"(?P<margin>\d+) e leva (?P<leverage>\d+)$"
    )
)
def opens_longs_and_shorts(  # noqa: PLR0917 - one argument per value of the step
    classic: ClassicStrategyFlows, flow: str, longs: str, shorts: str, margin: str, leverage: str
) -> None:
    assert sorted(classic.opened("long")) == sorted(quoted_names(longs))
    assert sorted(classic.opened("short")) == sorted(quoted_names(shorts))
    for asset in (*quoted_names(longs), *quoted_names(shorts)):
        outcome = classic.risk_outcome(flow, asset)
        assert outcome["tipo"] == "ApprovedOpening", outcome
        value, used = Decimal(str(outcome["value"])), int(str(outcome["leverage"]))
        assert (value / used, used) == (Decimal(margin), int(leverage))


@then("ogni posizione ha stop loss al 25% dal prezzo di ingresso e nessun take profit")
def stop_loss_at_a_quarter(classic: ClassicStrategyFlows) -> None:
    for asset in classic.opened():
        protections = classic.protections(FLOW, asset)
        [stop] = [each for each in protections if each.kind is ProtectionKind.STOP_LOSS]
        distance = abs(stop.trigger_price - REFERENCE_PRICE) / REFERENCE_PRICE
        assert distance == Decimal("0.25"), (asset, stop.trigger_price)
        assert not [each for each in protections if each.kind is ProtectionKind.TAKE_PROFIT]


@then(parsers.re(r'^"(?P<first>[^"]+)" e "(?P<second>[^"]+)" restano senza posizione$'))
def without_position(classic: ClassicStrategyFlows, first: str, second: str) -> None:
    assert not {first, second} & set(classic.opened())
    for asset in (first, second):
        assert classic.asset_decision(FLOW, asset)["azione"] == "mantieni"


@then(quoted('la decisione su "{asset}" è "{action}" con il motivo "{reason}"'))
def decision_with_reason(classic: ClassicStrategyFlows, asset: str, action: str, reason: str) -> None:
    decision = classic.asset_decision(FLOW, asset)
    assert (decision["azione"], decision["motivo"]) == (action, reason)


@then(quoted('la decisione su "{asset}" è "{action}"'))
def decision_on(classic: ClassicStrategyFlows, asset: str, action: str) -> None:
    assert classic.asset_decision(FLOW, asset)["azione"] == action


@then(quoted('"{flow}" chiude il long su "{asset}"'))
def closes_long(classic: ClassicStrategyFlows, flow: str, asset: str) -> None:
    assert classic.asset_decision(flow, asset)["azione"] == "chiudi"
    assert classic.closed() == [asset]


@then(quoted('"{flow}" non apre short'))
def no_short(classic: ClassicStrategyFlows, flow: str) -> None:
    assert classic.opened("short") == []
    assert classic.opened("long")
    assert classic.flow_cycles.last_record(flow).flow_id == classic.flow_cycles.flow(flow).id.value


@then(parsers.re(r'^"(?P<first>[^"]+)" è al posto (?P<one>\d+) e "(?P<second>[^"]+)" al posto (?P<two>\d+)$'))
def places(classic: ClassicStrategyFlows, first: str, one: str, second: str, two: str) -> None:
    assert classic.asset_decision(FLOW, first)["posto"] == int(one)
    assert classic.asset_decision(FLOW, second)["posto"] == int(two)


@then(quoted('"{asset}" è fuori classifica e il long su "{held}" si mantiene'))
def out_of_the_ranking(classic: ClassicStrategyFlows, asset: str, held: str) -> None:
    decision = classic.asset_decision(FLOW, asset)
    assert (decision["categoria"], decision["posto"], decision["azione"]) == ("fuori classifica", None, "mantieni")
    assert held not in classic.closed()


@then(quoted('"{flow}" mantiene tutte le posizioni'))
def keeps_everything(classic: ClassicStrategyFlows, flow: str) -> None:
    assets = classic.decision(flow)["asset"]
    assert isinstance(assets, list)
    assert {each["azione"] for each in assets} == {"mantieni"}
    assert classic.flow_cycles.platform.order_exchange.sent == []


@then(quoted('il ciclo registra "{note}"'))
def cycle_records(classic: ClassicStrategyFlows, note: str) -> None:
    assert classic.decision(FLOW)["nota"] == note
