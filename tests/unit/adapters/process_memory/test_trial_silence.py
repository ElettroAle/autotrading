"""What a trial does not do: no notice, no waiting order, no ledger and no cycle of a flow (ADR
le-prove-sono-entita-proprie-del-contesto-flows)."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from autotrading.adapters.outbound.process_memory.composition import process_memory_trial_silence_adapters
from autotrading.domain.flows.cycle_record import CycleOutcome, CycleRecord

PLANNED = datetime(2026, 10, 1, tzinfo=UTC)


def test_the_notices_the_waiting_orders_and_the_ledger_accept_and_do_nothing() -> None:
    suspended, reduced, blocked, waiting, executions, _ = process_memory_trial_silence_adapters()
    flow_id = uuid4()

    suspended.execute(flow_id, "alfa", "motivo")
    reduced.execute(flow_id, "alfa", "BTC", Decimal(2), Decimal(1))
    blocked.execute(flow_id, "alfa", "BTC", "motivo")
    waiting.execute(flow_id)
    executions.execute(object())


def test_every_cycle_of_a_trial_is_claimed_and_none_is_recorded() -> None:
    *_, cycles = process_memory_trial_silence_adapters()
    flow_id = uuid4()

    assert cycles.claim(flow_id, PLANNED)
    assert cycles.claim(flow_id, PLANNED)
    cycles.record(CycleRecord(flow_id, PLANNED, CycleOutcome.COMPLETED))
