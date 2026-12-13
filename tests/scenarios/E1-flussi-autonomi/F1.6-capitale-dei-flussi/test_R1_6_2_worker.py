import json
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from pytest_bdd import given, scenario, scenarios, then, when
from sqlalchemy import Engine

from autotrading.domain.flows.closed_position import CloseReason
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.unattributable import UnattributableItem, UnattributableKind
from autotrading.domain.notifications.chat_id import ChatId
from autotrading.domain.notifications.linked_chat import LinkedChat
from tests.support.activity import READ_AT, a_fill, a_position, an_activity
from tests.support.attribution import AttributionBench, amount, step
from tests.support.doubled_closings import (
    a_flow_of_a_new_tenant,
    closed_by_the_cycle,
    history_of,
    record,
    recorded_again_outside,
    statistics_of,
)
from tests.support.flow_cycles import FlowCycles
from tests.support.notifications import told_in
from tests.support.postgres import database_migrated_to
from tests.support.steps import quoted

CHAT = ChatId(4242)
FEATURE = (
    "E1-flussi-autonomi/F1.6-capitale-dei-flussi/R1.6.2-movimenti-non-attribuibili/"
    "worker/R1.6.2-movimenti-non-attribuibili.feature"
)
# The last migration before the repair of the closings recorded twice (Bug 825).
BEFORE_THE_REPAIR = "0067"

type MigratedDatabase = tuple[Engine, Callable[..., None]]


@pytest.mark.integration
@scenario(FEATURE, "Doppioni già registrati")
def test_closings_recorded_twice_already() -> None:
    """The closings recorded twice are repaired by a migration of the data (ADR
    riparazione-delle-chiusure-doppie-fuori-dalla-piattaforma): the scenario runs on PostgreSQL, as the integration
    tests do."""


# The literal path is how the architecture tests find the module that binds the file (ADR
# casi-della-descrizione-negli-scenari).
scenarios(
    "E1-flussi-autonomi/F1.6-capitale-dei-flussi/R1.6.2-movimenti-non-attribuibili/worker/R1.6.2-movimenti-non-attribuibili.feature"
)


@pytest.fixture
def bench() -> AttributionBench:
    return AttributionBench()


@pytest.fixture(name="flow_cycles")
def flow_cycles_of_the_worker() -> FlowCycles:
    """The same flow run by the worker: the position it expects is compared at the start of its cycle (Bug 155)."""
    return FlowCycles()


@pytest.fixture
def history_database(tmp_path: Path) -> Iterator[MigratedDatabase]:
    with database_migrated_to(tmp_path, BEFORE_THE_REPAIR) as migrated:
        yield migrated


@pytest.fixture
def doubled() -> dict[str, Flow]:
    """The flows whose history the scenario saved in the database, by name."""
    return {}


def recorded(bench: AttributionBench, account: str, kind: UnattributableKind) -> list[UnattributableItem]:
    account_id = bench.account(account)
    return [item for item in bench.readings.items if item.account_id == account_id and item.kind is kind]


@given(step(r'che "anna" ha il conto "{account}" con il solo flusso "{flow}" con asset "{asset}"'))
def single_flow(bench: AttributionBench, flow_cycles: FlowCycles, account: str, flow: str, asset: str) -> None:
    bench.add_flow(account, flow, (asset,))
    flow_cycles.add_flow("anna", flow, assets=(asset,), account=account)


@given(step(r'che "anna" ha collegato Telegram'))
def telegram_linked(flow_cycles: FlowCycles) -> None:
    tenant_id = flow_cycles.platform.tenant_of("anna")
    flow_cycles.platform.chats[tenant_id] = LinkedChat(tenant_id, CHAT)


@given(step(r'che il flusso "{flow}" ha aperto {a} "{asset}" con i propri ordini'))
def opened_by_flow(flow_cycles: FlowCycles, flow: str, a: str, asset: str) -> None:
    order, owner = uuid4(), flow_cycles.flow(flow)
    flow_cycles.platform.platform_orders.add(order, owner.assigned_account_id, owner.id)
    address = flow_cycles.credentials_of(flow).value("account_address")
    opening = a_fill(asset, order, size=amount(a), executed_at=READ_AT - timedelta(minutes=10))
    flow_cycles.platform.activity_reader.executions.setdefault(address, []).append(opening)


@given(
    step(r'che il flusso "{flow}" ha aperto altri {a} "{asset}" con un\'esecuzione pubblicata dopo la prima lettura')
)
def opened_late(flow_cycles: FlowCycles, flow: str, a: str, asset: str) -> None:
    order, owner = uuid4(), flow_cycles.flow(flow)
    flow_cycles.platform.platform_orders.add(order, owner.assigned_account_id, owner.id)
    address = flow_cycles.credentials_of(flow).value("account_address")
    late = a_fill(asset, order, size=amount(a), fill_id="2", executed_at=READ_AT - timedelta(minutes=5))
    flow_cycles.platform.activity_reader.late.setdefault(address, []).append(late)


@given(step(r'che sull\'exchange il conto "{account}" ha una posizione di {a} "{asset}"'))
def position_on_account(flow_cycles: FlowCycles, account: str, a: str, asset: str) -> None:
    (flow,) = flow_cycles.platform.flows.flows
    address = flow_cycles.credentials_of(flow.name.value, account).value("account_address")
    flow_cycles.platform.activity_reader.activities[address] = an_activity(
        positions=(a_position(asset, size=amount(a)),)
    )


@given(step(r'che sull\'exchange il conto "{account}" ha una posizione aperta su "{asset}"'))
def position_of_no_flow(bench: AttributionBench, account: str, asset: str) -> None:
    bench.extend(bench.account(account), positions=(a_position(asset),))


@given(step(r'che il flusso "{flow}" aveva una posizione aperta su "{asset}"'))
def position_seen_open(bench: AttributionBench, flow: str, asset: str) -> None:
    bench.previous_reading(bench.flow(flow).assigned_account_id, {flow: frozenset({asset})})


@given(step(r'che sull\'exchange la posizione su "{asset}" non c\'è più'))
def position_gone(bench: AttributionBench, asset: str) -> None:
    assert all(asset not in {p.asset for p in activity.positions} for activity in bench.exchange.activities.values())


@given(step(r'che sul conto "{account}" la procedura di verifica ha aperto e chiuso {a} "{asset}"'))
def verification_on_account(bench: AttributionBench, account: str, a: str, asset: str) -> None:
    account_id, opening, closing = bench.account(account), uuid4(), uuid4()
    bench.orders.add(opening, account_id, None, verification=True)
    bench.orders.add(closing, account_id, None, verification=True)
    size = amount(a)
    bench.extend(
        account_id,
        fills=(
            a_fill(asset, opening, size=size, fill_id="v1", executed_at=READ_AT - timedelta(minutes=2)),
            a_fill(
                asset,
                closing,
                size=-size,
                start_position=size,
                fill_id="v2",
                executed_at=READ_AT - timedelta(minutes=1),
            ),
        ),
    )


@given(step(r'che il saldo del conto "{account}" è aumentato di {a} USDC senza esecuzioni dei flussi'))
def balance_increased(bench: AttributionBench, account: str, a: str) -> None:
    account_id = bench.account(account)
    # A change within the threshold of the account is unexplained, beyond it an alarm (R3.3.1): the reference is large.
    reference = Decimal(100000)
    bench.previous_reading(account_id, reference_balance=reference)
    bench.show(account_id, replace(bench.activity_of(account_id), balance=reference + amount(a)))


@given(step(r'che per il conto "{account}" è già registrata una posizione non attribuibile su "{asset}"'))
def already_recorded(bench: AttributionBench, account: str, asset: str) -> None:
    bench.extend(bench.account(account), positions=(a_position(asset),))
    (flow,) = bench.store.flows
    bench.run_cycle(flow.name.value)
    assert len(recorded(bench, account, UnattributableKind.POSITION)) == 1


@when(step(r'il flusso "{flow}" esegue un ciclo'))
@when(step(r'il flusso "{flow}" esegue un altro ciclo'))
def run_cycle(bench: AttributionBench, flow: str) -> None:
    bench.run_cycle(flow)


@when(step(r'parte un ciclo del flusso "{flow}" in cui l\'agente apre "{asset}"'))
def cycle_opens(flow_cycles: FlowCycles, flow: str, asset: str) -> None:
    opening = {
        "asset": asset,
        "azione": "apri",
        "direzione": "long",
        "quota": 0.1,
        "leva": 1,
        "obiettivo": None,
        "stop": None,
        "invalidazione": None,
        "confidenza": 70,
        "ragionamento": "r",
    }
    flow_cycles.model.text = json.dumps({"decisioni": [opening]})
    flow_cycles.run(flow)


@then("nessun ordine è inviato")
def no_order(flow_cycles: FlowCycles) -> None:
    assert flow_cycles.platform.order_exchange.sent == []


@then(step(r'il flusso "{flow}" è in pausa con il motivo "{reason}"'))
def paused_with_reason(flow_cycles: FlowCycles, flow: str, reason: str) -> None:
    paused = flow_cycles.flow(flow)
    assert (paused.status, flow_cycles.platform.flows.pause_reasons[paused.id]) == (FlowStatus.PAUSED, reason)


@then(step(r'il flusso "{flow}" non è in pausa'))
def not_paused(flow_cycles: FlowCycles, flow: str) -> None:
    assert flow_cycles.flow(flow).status is FlowStatus.ACTIVE
    assert flow_cycles.flow(flow).id not in flow_cycles.platform.flows.pause_reasons


@then(step(r'le esecuzioni della procedura di verifica non appartengono al flusso "{flow}"'))
def verification_of_no_flow(bench: AttributionBench, flow: str) -> None:
    entries = [entry for recorded in bench.ledger.entries.values() for entry in recorded]
    owned = [entry for entry in entries if entry.execution.fill_id in {"v1", "v2"}]
    assert [entry.flow_id for entry in owned] == [None, None]
    assert bench.flow(flow).id not in bench.ledger.totals


@then(quoted('"anna" riceve la notifica "{title}" con le righe "{values}"'))
def notified(flow_cycles: FlowCycles, title: str, values: str) -> None:
    received = flow_cycles.platform.messenger.received_by(CHAT)
    assert told_in(received, title, values), received


@then(step(r'è registrata per il conto "{account}" una posizione non attribuibile su "{asset}"'))
def position_recorded(bench: AttributionBench, account: str, asset: str) -> None:
    assert [item.asset for item in recorded(bench, account, UnattributableKind.POSITION)] == [asset]


@then(step(r'la posizione su "{asset}" resta aperta sull\'exchange'))
def position_still_open(bench: AttributionBench, asset: str) -> None:
    assert any(asset in {p.asset for p in activity.positions} for activity in bench.exchange.activities.values())


@then(step(r'il flusso "{flow}" è nello stato "{status}"'))
def flow_status(bench: AttributionBench, flow: str, status: str) -> None:
    assert bench.flow(flow).status.value == status


@then(step(r'la posizione su "{asset}" compare nello storico del flusso "{flow}" come chiusa con il motivo "{reason}"'))
def closed_in_history(bench: AttributionBench, asset: str, flow: str, reason: str) -> None:
    flow_id = bench.flow(flow).id
    # Every closing reported outside the platform enters the history with this one reason (ADR 0045).
    assert [c.asset for c in bench.closed.closed if c.flow_id == flow_id] == [asset]
    assert reason == CloseReason.OUTSIDE_PLATFORM


@then(step(r'è registrata per il conto "{account}" una variazione del saldo non attribuibile di {a} USDC'))
def balance_change_recorded(bench: AttributionBench, account: str, a: str) -> None:
    assert [item.amount for item in recorded(bench, account, UnattributableKind.BALANCE_CHANGE)] == [amount(a)]


@then(quoted('"anna" non riceve alcuna notifica'))
def nothing_told(bench: AttributionBench) -> None:
    # The cycle found the change for the first time: no notice means it was not told, not that nothing was found.
    assert [item.kind for item in bench.new_items] == [UnattributableKind.BALANCE_CHANGE]
    assert (bench.position_notices.told, bench.fill_notices.told) == ([], [])


@then(step(r'per il conto "{account}" c\'è una sola registrazione della posizione non attribuibile su "{asset}"'))
def recorded_once(bench: AttributionBench, account: str, asset: str) -> None:
    items = recorded(bench, account, UnattributableKind.POSITION)
    assert [item.asset for item in items] == [asset]
    assert len(items) == 1


@given(step(r'che sul conto "{account}" c\'è un acquisto di {a} "{asset}" senza identificativo della piattaforma'))
def fill_without_platform_id(bench: AttributionBench, account: str, a: str, asset: str) -> None:
    account_id = bench.account(account)
    # The fills of the account are reconciled from its second reading on: the first one has nothing to compare with.
    bench.previous_reading(account_id)
    fill = a_fill(asset, None, size=amount(a), fill_id="manuale", executed_at=READ_AT - timedelta(minutes=1))
    bench.extend(account_id, fills=(fill,))


@then(
    step(r'per il conto "{account}" c\'è una sola registrazione dell\'esecuzione non attribuibile su "{asset}" di {a}')
)
def fill_recorded_once(bench: AttributionBench, account: str, asset: str, a: str) -> None:
    items = recorded(bench, account, UnattributableKind.FILL)
    assert [(item.reference, item.asset, item.amount) for item in items] == [("manuale", asset, amount(a))]


# Bug 825: a position closed by an order of the platform enters the history once.


@given(step(r'che il flusso "{flow}" tiene un long (?P<asset>[A-Z]+) sul conto'))
def holds_long(bench: AttributionBench, flow: str, asset: str) -> None:
    bench.hold(flow, asset)


@given(step(r'che un ciclo di "{flow}" chiude il long con un ordine della piattaforma'))
def cycle_closes_long(bench: AttributionBench, flow: str) -> None:
    (asset,) = bench.flow(flow).configuration.assets
    bench.close_by_cycle(flow, asset)


@when(step(r"la riconciliazione di fine ciclo e il controllo periodico dello stesso conto girano insieme"))
def reconciled_together(bench: AttributionBench) -> None:
    (flow,) = bench.store.flows
    bench.reconcile_together(flow.name.value)


@when(step(r"il long si chiude con un ordine che la piattaforma non ha mandato"))
def closed_by_an_order_of_nobody(bench: AttributionBench) -> None:
    (flow,) = bench.store.flows
    (asset,) = flow.configuration.assets
    bench.close(flow.name.value, asset, None)
    # The platform finds it at the reconciliation of the next cycle.
    bench.run_cycle(flow.name.value)


@then(
    step(
        r"""lo storico di "{flow}" ha una sola chiusura di (?P<asset>[A-Z]+), col motivo della decisione dell'agente"""
    )
)
def closed_once_by_the_agent(bench: AttributionBench, flow: str, asset: str) -> None:
    assert [reason for closed, reason in bench.history(flow) if closed == asset].count(CloseReason.AGENT) == 1


@then(step(r'nessuna chiusura di (?P<asset>[A-Z]+) col motivo "{reason}"'))
def no_closing_with_reason(bench: AttributionBench, asset: str, reason: str) -> None:
    (flow,) = bench.store.flows
    assert (asset, CloseReason(reason)) not in bench.history(flow.name.value)


@then(step(r'lo storico di "{flow}" ha una chiusura di (?P<asset>[A-Z]+) col motivo "{reason}"'))
def closed_with_reason(bench: AttributionBench, flow: str, asset: str, reason: str) -> None:
    assert bench.history(flow) == [(asset, CloseReason(reason))]


@given(
    step(
        r'che lo storico di "{flow}" ha una chiusura di (?P<asset>[A-Z]+) col motivo "{reason}", risultato 0 e nessuna '
        r"esecuzione fuori dalla piattaforma, registrata pochi secondi dopo una chiusura di (?P=asset) con un ordine "
        r"della piattaforma"
    )
)
def doubled_closing_recorded(
    history_database: MigratedDatabase, doubled: dict[str, Flow], flow: str, asset: str, reason: str
) -> None:
    database, _ = history_database
    owner = doubled[flow] = a_flow_of_a_new_tenant(database, flow)
    again = recorded_again_outside(owner, asset)
    assert again.reason == CloseReason(reason)
    record(database, closed_by_the_cycle(owner, asset), again)
    assert statistics_of(database, owner).operations == 2


@when(step(r"la piattaforma si aggiorna"))
def platform_updated(history_database: MigratedDatabase) -> None:
    _, migrate_the_rest = history_database
    migrate_the_rest()


@then(step(r'lo storico e le statistiche di "{flow}" non contano più la chiusura doppia'))
def doubled_closing_gone(history_database: MigratedDatabase, doubled: dict[str, Flow], flow: str) -> None:
    database, _ = history_database
    assert [reason for _, reason, _ in history_of(database, doubled[flow])] == [CloseReason.AGENT]
    assert statistics_of(database, doubled[flow]).operations == 1
