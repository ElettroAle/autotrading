"""A row of the ranking as the tool answers it: a flow or a trial, as the API says it (R4.2.4)."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from autotrading.adapters.inbound.mcp.reading_views import FlowRankingView
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow_cost import FlowCost
from autotrading.domain.flows.flow_ranking import FlowRanking, RankedTrial
from autotrading.domain.flows.flow_statistics import FlowStatistics
from autotrading.domain.flows.model_cutoff import CutoffNotice
from autotrading.domain.flows.trial import TrialPeriod

SINCE = datetime(2026, 10, 1, tzinfo=UTC)


def _row() -> FlowRanking:
    zero = Decimal(0)
    snapshot = EquitySnapshot(uuid4(), SINCE, Decimal(100), zero, zero, zero, zero)
    return FlowRanking.of(snapshot.flow_id, "alfa", [snapshot], FlowStatistics.of([], FlowCost.of(()), [snapshot]))


def test_a_flow_has_no_fields_of_a_trial() -> None:
    view = FlowRankingView.of(_row())

    assert (view.kind, view.trial_id, view.trial_since, view.trial_until) == ("flow", None, None, None)


def test_a_trial_has_its_id_and_its_period() -> None:
    trial = RankedTrial(uuid4(), TrialPeriod(SINCE, SINCE + timedelta(days=2)))
    row = _row()
    ranked = FlowRanking(
        row.flow_id, row.flow_name, row.return_percent, row.max_drawdown_percent, row.statistics, trial=trial
    )

    view = FlowRankingView.of(ranked)

    assert (view.kind, view.trial_id, view.trial_since, view.trial_until) == (
        "trial",
        str(trial.id),
        "2026-10-01T00:00:00Z",
        "2026-10-03T00:00:00Z",
    )


def test_a_trial_carries_the_warning_on_the_cutoff_of_its_model() -> None:
    notice = CutoffNotice(True, "viziata")
    trial = RankedTrial(uuid4(), TrialPeriod(SINCE, SINCE + timedelta(days=2)), notice)

    flow = FlowRankingView.of(_row())
    ranked = FlowRankingView.of(replace(_row(), trial=trial))

    assert (flow.potentially_tainted, flow.cutoff_warning) == (False, None)
    assert (ranked.potentially_tainted, ranked.cutoff_warning) == (True, "viziata")
