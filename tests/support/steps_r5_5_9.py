"""R5.5.9: the volatility of the last days of the indicators, read by the worker and chosen from the MCP tools
(ADR volatilita-giornaliera-nella-fonte-indicatori).
"""

from dataclasses import dataclass, field
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, then, when

from tests.support.flow_cycles import FlowCycles
from tests.support.mcp_session import McpSession, body_of
from tests.support.parallel_market_reads_steps import *  # noqa: F403 - the reading of the indicators of an asset
from tests.support.parallel_market_reads_steps import ASSET, DAILY, IndicatorsReading
from tests.support.steps import quoted

KEY = "volatilita_giorni"
PREFIX = "tendenza.volatilita_"


@dataclass
class McpChoice:
    """What the MCP client asked and read back."""

    flow_cycles: FlowCycles
    detail: dict[str, object] = field(default_factory=dict)
    status: int = 0


@pytest.fixture(name="flow_cycles")
def flow_cycles_of_the_worker() -> FlowCycles:
    return FlowCycles()


@pytest.fixture
def choice(flow_cycles: FlowCycles) -> McpChoice:
    return McpChoice(flow_cycles)


@given(parsers.parse("un flusso con la fonte indicatori attiva e «volatilita_giorni» {days:d}"))
def flow_with_the_volatility(reading: IndicatorsReading, days: int) -> None:
    reading.settings[KEY] = (days,)


@given("un flusso con la fonte indicatori attiva senza «volatilita_giorni»")
def flow_without_the_volatility(reading: IndicatorsReading) -> None:
    assert KEY not in reading.settings


@given(parsers.parse("le chiusure giornaliere dell'asset sono {first:d}, {second:d} e {third:d}"))
def known_closes(reading: IndicatorsReading, first: int, second: int, third: int) -> None:
    reading.market.closes[ASSET, DAILY] = [Decimal(first), Decimal(second), Decimal(third)]


@given(parsers.parse("l'asset ha solo {count:d} giornate chiuse"))
def few_days(reading: IndicatorsReading, count: int) -> None:
    reading.market.closes[ASSET, DAILY] = [Decimal(100 + index) for index in range(count)]


@then(parsers.parse("l'agente riceve «{key}» circa {expected}"))
def volatility_received(reading: IndicatorsReading, key: str, expected: str) -> None:
    assert abs(Decimal(reading.values[key]) - Decimal(expected.replace(",", "."))) < Decimal("0.001")


@then("l'agente non riceve alcun valore di volatilità e le candele giornaliere non sono chieste")
def no_volatility(reading: IndicatorsReading) -> None:
    assert reading.values
    assert not [key for key in reading.values if key.startswith(PREFIX)]
    assert DAILY not in reading.asked_inside_the_group()


@then(parsers.parse("«{key}» compare tra i dati mancanti"))
def volatility_missing(reading: IndicatorsReading, key: str) -> None:
    assert key not in reading.values
    assert key in reading.values["dati_mancanti"]


@when(quoted('il client MCP di "{user}" sceglie per "{flow}" la volatilità a {days} giorni'))
def mcp_chooses(choice: McpChoice, user: str, flow: str, days: str) -> None:
    choice.flow_cycles.add_flow(user, flow, assets=("BTC",))
    flow_id = str(choice.flow_cycles.flow(flow).id.value)
    session = McpSession(choice.flow_cycles.platform)
    adapter = {"name": "Hyperliquid", "parameters": {KEY: [int(days)]}}
    modification = {"sources": [{"name": "indicatori", "adapters": [adapter]}]}
    result = session.call_as(user, "modify_flow", {"flow_id": flow_id, "modification": modification})
    assert not result.is_error, result.content
    choice.detail = body_of(session.call_as(user, "get_flow", {"flow_id": flow_id}))


@then(quoted('il dettaglio di "{flow}" letto dagli strumenti riporta la volatilità a {days} giorni'))
def detail_reports_it(choice: McpChoice, flow: str, days: str) -> None:
    assert choice.detail["id"] == str(choice.flow_cycles.flow(flow).id.value)
    assert f"'{KEY}': [{days}]" in str(choice.detail)


@when("un client MCP senza accesso chiede di modificare un flusso")
def unauthenticated_call(choice: McpChoice) -> None:
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "modify_flow", "arguments": {}}}
    choice.status = McpSession(choice.flow_cycles.platform).post("/mcp", body).status_code


@then("la richiesta è rifiutata come non autenticata")
def rejected(choice: McpChoice) -> None:
    assert choice.status == 401
