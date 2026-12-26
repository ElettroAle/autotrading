"""ADR-aperture-controllate-dopo-le-chiusure-del-ciclo (Bug 782): in a cycle with an approved close every opening waits
for the closes. The rule that defers it lives in one point of the domain, the risk check; the review of the cycle hands
the openings waiting for the closes to the second step, named for them, which checks them on the state read after the
closes; the record keeps the liquidity each was checked with, and the rule of the context says it.
"""

import ast
import inspect
from decimal import Decimal
from pathlib import Path
from typing import get_type_hints

from autotrading.adapters.outbound.json.cycle_journal import JsonCycleJournalAdapter
from autotrading.application.flows import cycle_graph, review_cycle_risk
from autotrading.application.flows import ports as flow_ports
from autotrading.domain.flows.cycle_step import CycleStep
from autotrading.domain.flows.risk_outcome import DeferredOpening
from tests.support.architecture import REPOSITORY_ROOT, SourceModule, source_modules

DEFERRAL = DeferredOpening.__name__
DEFERRAL_HOME = "domain/flows/risk_check.py"
CONTEXT_RULE = REPOSITORY_ROOT / ".claude" / "rules" / "context-flows.md"
ADR_NAME = "aperture-controllate-dopo-le-chiusure-del-ciclo"


def deferring_modules(modules: list[SourceModule]) -> set[str]:
    """The modules that build an opening deferred to the closes: the ones that decide the deferral."""
    return {
        module.path
        for module in modules
        for node in ast.walk(module.tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == DEFERRAL
    }


def test_adr_aperture_dopo_le_chiusure_the_deferral_is_decided_in_one_point_of_the_domain() -> None:
    assert deferring_modules(source_modules()) == {DEFERRAL_HOME}


def test_adr_aperture_dopo_le_chiusure_a_deferral_decided_outside_the_risk_check_is_found() -> None:
    violating = SourceModule.parse(
        "application/flows/review_cycle_risk.py", "outcome = DeferredOpening(intent.asset, intent)"
    )
    conforming = SourceModule.parse(DEFERRAL_HOME, "outcome = DeferredOpening(intent.asset, intent)")

    assert deferring_modules([violating, conforming]) == {"application/flows/review_cycle_risk.py", DEFERRAL_HOME}


def test_adr_aperture_dopo_le_chiusure_the_review_hands_the_waiting_openings_to_the_second_step() -> None:
    review = inspect.getsource(review_cycle_risk)
    graph = Path(inspect.getfile(cycle_graph)).read_text("utf-8")
    port = get_type_hints(flow_ports.OpeningsAfterClosesPort.execute)

    assert "openings_after_closes(outcomes)" in review
    assert "reversing" not in review
    assert '"open_after_closes" if state["review"].opens_after_closes' in graph
    assert port["review"].__origin__ is flow_ports.RiskReview
    assert port["return"].__origin__ is flow_ports.ExecutionsAfterCloses
    assert inspect.getsource(flow_ports.RiskReview).count("reversing") == 0


def test_adr_aperture_dopo_le_chiusure_the_record_keeps_the_liquidity_each_opening_was_checked_with() -> None:
    executed = flow_ports.ExecutionsAfterCloses((), (), {"SOL": Decimal(2400)})

    document = JsonCycleJournalAdapter("dev").describe(CycleStep.ORDER_EXECUTION, executed)

    assert document["liquidita_controllata"] == {"SOL": "2400"}
    assert document["aperture_dopo_le_chiusure"] == []


def test_adr_aperture_dopo_le_chiusure_the_rule_of_the_context_says_it() -> None:
    rule = CONTEXT_RULE.read_text("utf-8")

    assert f"(ADR {ADR_NAME})" in rule
    assert "una chiusura non libera liquidità prima dell'esecuzione" not in rule
