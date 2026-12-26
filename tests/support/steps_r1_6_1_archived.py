"""Bug 812 and Bug 815: the totals and the state of a flow after its stop and its archiving (ADR
conto-riletto-e-stato-dopo-lo-stop-e-l-archiviazione-del-flusso).

The periodic check runs as the worker composes it, on the adapters in memory of the reconciliation of the accounts;
the state is read with the use case the API composes, on the accounts of the attribution of the requirement.
"""

from dataclasses import dataclass, replace
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from pytest_bdd import given, then, when

from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.ledger import FlowTotals
from tests.support.account_reconciliations import ACCOUNT, INTERVAL, Bench
from tests.support.activity import a_fill, a_position
from tests.support.attribution import AttributionBench

ASSET = "BTC"
ARCHIVED, TAKER = "archiviato", "subentrato"
ARCHIVED_ACCOUNT = "test-archiviato"
CAPITAL = Decimal(500)
# What the flow had realized before its stop, and what the closing of its stop realized.
REALIZED_BEFORE = Decimal("-69.57")
CLOSING_PNL = Decimal("28.75")
# The position the flow that took the asset opened, as the exchange shows it.
TAKER_MARGIN = Decimal("479.55")
TAKER_UNREALIZED_PNL = Decimal("-20.36")
JUST_NOW = timedelta(0)


@dataclass
class ArchivedAccount:
    """The account of the archived flow as the periodic check of the worker finds it."""

    bench: Bench
    flow: Flow | None = None

    @property
    def archived(self) -> Flow:
        assert self.flow is not None
        return self.flow

    def archive_read(self, *open_assets: str, ago: timedelta) -> None:
        """The flow archived on the account, with the assets it had open at the last reading, that long ago."""
        self.flow = self.bench.flow(ASSET, status=FlowStatus.ARCHIVED)
        self.bench.read_with(self.flow, *open_assets, ago=ago)

    def close_at_the_stop(self) -> None:
        """The closing the stop of the flow sent: on the exchange, and not yet in the ledger."""
        flow, order = self.archived, uuid4()
        self.bench.ledger.totals[flow.id] = FlowTotals(flow.id, REALIZED_BEFORE)
        self.bench.ledger.expect(flow.id, ASSET, Decimal(1))
        self.bench.orders.add(order, ACCOUNT, flow.id)
        closing = a_fill(ASSET, order, realized_pnl=CLOSING_PNL, size=Decimal(-1), start_position=Decimal(1))
        self.bench.activity.executions[ACCOUNT] = [closing]


@pytest.fixture
def archived_account() -> ArchivedAccount:
    return ArchivedAccount(Bench())


@given("un flusso fermato e archiviato le cui posizioni erano aperte all'ultima lettura del conto")
def archived_with_positions_at_the_last_reading(archived_account: ArchivedAccount) -> None:
    archived_account.archive_read(ASSET, ago=JUST_NOW)
    archived_account.close_at_the_stop()


@given("l'intervallo di riconciliazione del conto è trascorso")
def interval_passed(archived_account: ArchivedAccount) -> None:
    archived_account.bench.clock.current += INTERVAL


@given("un flusso archiviato senza posizioni aperte all'ultima lettura del conto")
def archived_without_positions_at_the_last_reading(archived_account: ArchivedAccount) -> None:
    archived_account.archive_read(ago=INTERVAL)


@when("gira il controllo periodico dei conti")
def periodic_check(archived_account: ArchivedAccount) -> None:
    archived_account.bench.check()


@then("il conto viene riconciliato")
def account_reconciled(archived_account: ArchivedAccount) -> None:
    bench = archived_account.bench
    assert bench.activity.read == [ACCOUNT]
    reading = bench.readings.last_reading(ACCOUNT)
    assert reading is not None
    assert not any(reading.open_assets.values())


@then("l'esecuzione della chiusura entra nei totali del flusso")
def closing_in_the_totals(archived_account: ArchivedAccount) -> None:
    totals = archived_account.bench.ledger.totals[archived_account.archived.id]
    assert totals.realized_pnl == REALIZED_BEFORE + CLOSING_PNL
    assert totals.expected(ASSET) == 0


@then("il conto non viene letto")
def account_not_read(archived_account: ArchivedAccount) -> None:
    assert archived_account.bench.activity.read == []


@given("un flusso archiviato che operava su BTC")
def archived_flow_on_the_asset(bench: AttributionBench) -> None:
    flow = replace(bench.add_flow(ARCHIVED_ACCOUNT, ARCHIVED, (ASSET,), CAPITAL), status=FlowStatus.ARCHIVED)
    bench.store.flows[-1] = flow
    bench.ledger.totals[flow.id] = FlowTotals(flow.id, REALIZED_BEFORE)


@given("un altro flusso sullo stesso conto con una posizione aperta su BTC")
def taker_with_an_open_position(bench: AttributionBench) -> None:
    bench.add_flow(ARCHIVED_ACCOUNT, TAKER, (ASSET,), CAPITAL)
    position = a_position(ASSET, margin=TAKER_MARGIN, unrealized_pnl=TAKER_UNREALIZED_PNL)
    bench.extend(bench.account(ARCHIVED_ACCOUNT), positions=(position,))


@when("l'utente legge lo stato del flusso archiviato")
def read_the_archived_state(bench: AttributionBench) -> None:
    bench.consult(ARCHIVED)


@then("lo stato non riporta posizioni aperte")
def no_open_positions(bench: AttributionBench) -> None:
    assert bench.consulted().positions == ()


@then("margine e risultato non realizzato sono zero")
def no_margin_nor_unrealized_pnl(bench: AttributionBench) -> None:
    state = bench.consulted()
    assert (state.margin, state.unrealized_pnl) == (Decimal(0), Decimal(0))


@then("il valore del flusso viene dai soli totali del registro")
def value_from_the_totals(bench: AttributionBench) -> None:
    assert bench.consulted().total_value == CAPITAL + REALIZED_BEFORE
