"""ADR-apertura-con-quota-zero-senza-ordine (Bug 777): an opening with quota 0 is no opening. The risk check blocks it
before every other check, with one reason built in one place of the domain next to the other reasons of a block, so the
opening of a reversal with quota 0 is blocked by the same check after its close; the choice of the openings to tell
leaves it out; the scenarios of the Bug are a rule of R1.5.4 on the worker.
"""

import ast
import inspect
import textwrap
from pathlib import Path

from autotrading.domain.flows import opening_review, risk_outcome, trade_intent
from autotrading.domain.flows.risk_check import RiskCheck

REPOSITORY = Path(__file__).resolve().parents[2]
SOURCES = REPOSITORY / "src" / "autotrading"
REASON = "quota 0: nessuna apertura"
FEATURE = (
    REPOSITORY
    / "specs/E1-flussi-autonomi/F1.5-rischio-ed-esecuzione/R1.5.4-importo-minimo-dell-exchange/worker"
    / "R1.5.4-importo-minimo-dell-exchange.feature"
)


def modules_containing(text: str) -> set[Path]:
    return {path for path in SOURCES.rglob("*.py") if text in path.read_text("utf-8")}


def test_adr_apertura_con_quota_zero_the_reason_is_built_in_one_place_next_to_the_other_reasons_of_a_block() -> None:
    assert modules_containing(REASON) == {Path(inspect.getfile(risk_outcome))}
    assert risk_outcome.BlockedDecision.zero_quota("BTC").reason == REASON


def test_adr_apertura_con_quota_zero_the_rule_of_the_quota_lives_in_the_intent_of_an_opening() -> None:
    assert modules_containing("margin_fraction == 0") == {Path(inspect.getfile(trade_intent))}
    assert isinstance(inspect.getattr_static(trade_intent.OpenIntent, "has_zero_quota"), property)


def test_adr_apertura_con_quota_zero_the_risk_check_blocks_it_before_every_other_check() -> None:
    function = ast.parse(textwrap.dedent(inspect.getsource(RiskCheck._opening))).body[0]
    assert isinstance(function, ast.FunctionDef)
    first = next(statement for statement in function.body if isinstance(statement, ast.If))

    assert ast.unparse(first.test) == "intent.has_zero_quota"
    assert ast.unparse(first.body[0]) == "return BlockedDecision.zero_quota(intent.asset)"


def test_adr_apertura_con_quota_zero_the_choice_of_the_openings_to_tell_leaves_it_out() -> None:
    assert "has_zero_quota" in inspect.getsource(opening_review.blocked_openings)


def test_adr_apertura_con_quota_zero_the_scenarios_of_the_bug_are_a_rule_of_r1_5_4_on_the_worker() -> None:
    rules = [line.strip() for line in FEATURE.read_text("utf-8").splitlines() if line.strip().startswith("Regola:")]

    assert [rule for rule in rules if rule.endswith("(Bug 777)")]
