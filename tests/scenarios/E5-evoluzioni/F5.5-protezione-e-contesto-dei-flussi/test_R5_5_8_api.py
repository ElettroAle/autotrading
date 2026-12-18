"""The scenario of R5.5.8 that the API realizes: a switch of the series of a timeframe admits only 0 and 1, as the API
checks the configuration of a flow (ADR serie-di-un-timeframe-disattivabili-nella-fonte-indicatori)."""

import pytest
from pytest_bdd import parsers, scenarios, then, when

from tests.support.flow_cycles import FlowCycles
from tests.support.steps_r5_5_4 import INDICATORS, RegimeData

USER, FLOW, ASSET, ADAPTER = "anna", "alfa", "NEAR", "Hyperliquid"

scenarios(
    "E5-evoluzioni/F5.5-protezione-e-contesto-dei-flussi/R5.5.8-serie-di-un-timeframe-disattivabili/api/R5.5.8-serie-di-un-timeframe-disattivabili.feature"
)


@pytest.fixture
def configured() -> RegimeData:
    """A flow of a user with the indicators of the adapter of the market, as the user configures them."""
    flows = RegimeData(FlowCycles(), ADAPTER)
    flows.flow_cycles.add_flow(USER, FLOW, assets=(ASSET,), sources=(INDICATORS,))
    return flows


@when(parsers.parse("l'utente configura la fonte indicatori di un flusso con «{key}» a {value:d}"))
def configures_the_indicators(configured: RegimeData, key: str, value: int) -> None:
    configured.modify(USER, FLOW, key, value)


@then(parsers.parse("la configurazione è rifiutata con «{reason}»"))
def configuration_refused(configured: RegimeData, reason: str) -> None:
    assert configured.error is not None
    assert str(configured.error) == reason
    assert configured.flow_cycles.flow(FLOW).configuration.version == configured.version_before
