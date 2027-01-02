"""The trials as the tools answer them: the same values the API gives (R4.2.1)."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

from autotrading.adapters.inbound.mcp.trial_views import (
    TrialCycleView,
    TrialDetailView,
    TrialEstimateView,
    TrialStatisticsView,
    TrialSummaryView,
)
from autotrading.application.flows.estimate_trial import TrialEstimate
from autotrading.application.flows.read_trial import TrialView
from autotrading.domain.flows.cycle_record import CycleOutcome
from autotrading.domain.flows.model_cutoff import CutoffNotice, CutoffOrigin, ModelCutoff
from autotrading.domain.flows.recorded_decision import DecisionAction, RecordedDecision
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.flows.trial import TrialChanges, TrialStatus
from autotrading.domain.flows.trial_cost import TrialCostEstimate
from autotrading.domain.flows.trial_results import TrialCycle, TrialEquity, TrialResults, TrialStatistics
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.support.closings import a_closing
from tests.support.trial_values import ASKED, SINCE, UNTIL, a_snapshot, a_trial


def test_the_estimate_gives_the_cycles_the_cost_and_the_terms() -> None:
    view = TrialEstimateView.of(TrialEstimate(a_trial(TenantId.new()), TrialCostEstimate.without_model()))

    assert view == TrialEstimateView(
        48, None, 0, Decimal(0), None, None, None, False, None, Decimal(500), Decimal("0.1")
    )


def test_the_estimate_of_a_trial_with_a_model_gives_its_calls_cost_and_cutoff() -> None:
    trial = replace(a_trial(TenantId.new()), model="modello")
    cost = TrialCostEstimate(48, Decimal("0.5"), "prezzi")
    cutoff = ModelCutoff(date(2027, 1, 1), CutoffOrigin.CATALOG)
    notice = CutoffNotice(True, "viziata")

    view = TrialEstimateView.of(TrialEstimate(trial, cost, cutoff, notice))

    assert (view.model, view.model_calls, view.model_cost_usd, view.cost_basis) == (
        "modello",
        48,
        Decimal("0.5"),
        "prezzi",
    )
    assert (view.model_cutoff, view.cutoff_origin, view.potentially_tainted, view.cutoff_warning) == (
        date(2027, 1, 1),
        "catalogo",
        True,
        "viziata",
    )


def test_the_summary_says_what_was_asked_and_where_the_trial_stands() -> None:
    trial = replace(
        a_trial(TenantId.new()),
        changes=TrialChanges(parameters={"forti": "2"}, assets=("ETH",)),
        status=TrialStatus.FAILED,
        failure="motivo",
        notes=("nota",),
    )

    view = TrialSummaryView.of(trial)

    assert (view.id, view.flow_id, view.flow_name, view.version) == (
        trial.id.value,
        trial.subject.flow_id.value,
        "alfa",
        2,
    )
    assert (view.status, view.since, view.until, view.requested_at) == ("fallita", SINCE, UNTIL, ASKED)
    assert (view.parameters, view.assets, view.failure, view.notes) == ({"forti": "2"}, ("ETH",), "motivo", ("nota",))
    assert (view.cycle_minutes, view.cycles_done, view.cycles_total, view.started_at) == (60, 0, 48, None)


def test_a_detail_without_equity_has_no_figures() -> None:
    view = TrialDetailView.of(TrialView(a_trial(TenantId.new()), TrialResults((), ()), None))

    assert (view.statistics, view.equity, view.positions) == (None, (), ())
    assert TrialStatisticsView.of(None) is None


def test_a_detail_gives_the_equity_the_positions_and_the_figures() -> None:
    trial = a_trial(TenantId.new())
    position = a_closing(TradeSide.SHORT, "ETH", UNTIL, Decimal(-3))
    results = TrialResults((TrialEquity(a_snapshot(SINCE, "50"), Decimal(510)),), (position,))

    view = TrialDetailView.of(TrialView(trial, results, TrialStatistics.of(results)))

    [point] = view.equity
    assert (point.at, point.equity, point.btc_value) == (SINCE, Decimal(550), Decimal(510))
    [closed] = view.positions
    assert (closed.asset, closed.side, closed.closed_at, closed.net_pnl) == ("ETH", "short", UNTIL, Decimal(-3))
    assert view.statistics is not None
    assert (view.statistics.return_percent, view.statistics.btc_return_percent) == (
        Decimal("10.00"),
        Decimal("2.00"),
    )


def test_a_cycle_gives_its_decisions_with_the_direction_only_of_an_opening() -> None:
    decisions = (
        RecordedDecision("BTC", DecisionAction.OPEN, TradeSide.LONG, None, "forte"),
        RecordedDecision("ETH", DecisionAction.HOLD, None, None, "stabile"),
    )
    cycle = TrialCycle(SINCE, CycleOutcome.FAILED, decisions, {"risk_check": "x"}, "motivo")

    view = TrialCycleView.of(cycle)

    assert (view.planned_at, view.outcome, view.documents, view.failure) == (
        SINCE,
        "fallito",
        {"risk_check": "x"},
        "motivo",
    )
    assert [(each.asset, each.action, each.direction, each.reasoning) for each in view.decisions] == [
        ("BTC", "apri", "long", "forte"),
        ("ETH", "mantieni", None, "stabile"),
    ]


def test_the_change_of_the_curve_is_written_with_two_decimals_and_never_as_a_loss_of_nothing() -> None:
    trial = a_trial(TenantId.new())
    points = tuple(TrialEquity(a_snapshot(at, "-600"), None) for at in (SINCE, UNTIL))

    view = TrialDetailView.of(TrialView(trial, TrialResults(points, ()), None))

    assert [point.change_percent for point in view.equity] == ["0.00", "0.00"]


def test_the_summary_tells_the_model_asked_apart_from_the_one_changed_for_the_trial() -> None:
    saved = replace(a_trial(TenantId.new()), model="modello")
    changed = replace(saved, model="altro", changes=TrialChanges(model="altro"))

    assert (TrialSummaryView.of(saved).model, TrialSummaryView.of(saved).changed_model) == ("modello", None)
    assert (TrialSummaryView.of(changed).model, TrialSummaryView.of(changed).changed_model) == ("altro", "altro")
