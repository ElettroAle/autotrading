"""What the loss thresholds of a trial keep: its equities and its suspended openings (R3.2.2)."""

from datetime import timedelta
from uuid import uuid4

from autotrading.domain.flows.loss_guard import NO_REFERENCES
from autotrading.domain.flows.openings_suspension import NOT_SUSPENDED, OpeningsStatus, OpeningsSuspension
from autotrading.domain.flows.trial_ledger import TrialLedger
from tests.support.trial_values import HOUR, SINCE, a_snapshot

FLOW = uuid4()
MIDNIGHT = SINCE + timedelta(days=1)


def test_without_recorded_equity_there_is_no_reference_and_nothing_is_suspended() -> None:
    ledger = TrialLedger()

    assert ledger.loss_references(FLOW, MIDNIGHT, SINCE, MIDNIGHT) == NO_REFERENCES
    assert ledger.status(FLOW) == NOT_SUSPENDED


def test_the_references_are_taken_among_the_recorded_equities_up_to_now() -> None:
    ledger = TrialLedger()
    first, best, midnight, later, future = (
        a_snapshot(SINCE, "0"),
        a_snapshot(SINCE + HOUR, "80"),
        a_snapshot(MIDNIGHT, "20"),
        a_snapshot(MIDNIGHT + HOUR, "-10"),
        a_snapshot(MIDNIGHT + 2 * HOUR, "500"),
    )
    for snapshot in (first, best, midnight, later, future):
        ledger.record(snapshot)

    references = ledger.loss_references(FLOW, MIDNIGHT, SINCE, MIDNIGHT + HOUR)

    assert (references.daily, references.peak) == (midnight, best)


def test_a_suspension_keeps_the_last_resume_and_a_resume_lifts_the_suspension() -> None:
    ledger = TrialLedger()
    suspension = OpeningsSuspension("perdita", MIDNIGHT)

    ledger.resume(FLOW, SINCE)
    ledger.suspend(FLOW, suspension)
    assert ledger.status(FLOW) == OpeningsStatus(suspension, SINCE)

    ledger.resume(FLOW, MIDNIGHT + HOUR)
    assert ledger.status(FLOW) == OpeningsStatus(None, MIDNIGHT + HOUR)
