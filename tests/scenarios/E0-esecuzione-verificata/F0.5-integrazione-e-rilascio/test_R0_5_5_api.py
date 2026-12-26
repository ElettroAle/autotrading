import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tools.dependabot_eligibility import DEPENDABOT, Verdict, evaluate

scenarios(
    "E0-esecuzione-verificata/F0.5-integrazione-e-rilascio/R0.5.5-integrazione-automatica-degli-aggiornamenti-delle-dipendenze/api/R0.5.5-integrazione-automatica-degli-aggiornamenti-delle-dipendenze.feature"
)

PERSON = "persona-del-progetto"
ADMITTED_BY_OUTCOME = {
    "ammessa all'integrazione automatica": True,
    "lasciata all'integrazione a mano": False,
}
RELEASE_NOTES = "<details>\n<summary>Release notes</summary>\nBumps unrelated from 1.0.0 to 9.0.0.\n</details>"


def single_update_description(dependency: str, current: str, target: str) -> str:
    return (
        f"Bumps [{dependency}](https://github.com/example/{dependency}) from {current} to {target}.\n{RELEASE_NOTES}\n"
    )


def group_description(rows: list[list[str]]) -> str:
    names = " and ".join(f"[{dependency}](https://github.com/example/{dependency})" for dependency, _, _ in rows)
    updates = "\n\n".join(
        f"Updates `{dependency}` from {current} to {target}\n{RELEASE_NOTES}" for dependency, current, target in rows
    )
    return f"Bumps the minor-patch group with {len(rows)} updates: {names}.\n\n{updates}\n"


@pytest.fixture
def pull_request() -> dict[str, str]:
    return {}


@pytest.fixture
def evaluation() -> dict[str, Verdict]:
    return {}


@given(parsers.parse('che Dependabot apre una pull request che aggiorna "{dependency}" da "{current}" a "{target}"'))
def dependabot_single_update(pull_request: dict[str, str], dependency: str, current: str, target: str) -> None:
    pull_request.update(author=DEPENDABOT, description=single_update_description(dependency, current, target))


@given("che Dependabot apre una pull request di gruppo con questi aggiornamenti:")
def dependabot_group_update(pull_request: dict[str, str], datatable: list[list[str]]) -> None:
    rows = [[cell.strip() for cell in row] for row in datatable[1:]]
    pull_request.update(author=DEPENDABOT, description=group_description(rows))


@given("che Dependabot apre una pull request senza aggiornamenti riconoscibili")
def dependabot_without_updates(pull_request: dict[str, str]) -> None:
    pull_request.update(
        author=DEPENDABOT,
        description="Updates the requirements on [ruff](https://github.com/example/ruff) to permit the latest version.",
    )


@given(parsers.parse('che una persona apre una pull request che aggiorna "{dependency}" da "{current}" a "{target}"'))
def person_single_update(pull_request: dict[str, str], dependency: str, current: str, target: str) -> None:
    pull_request.update(author=PERSON, description=single_update_description(dependency, current, target))


@when("la pipeline valuta la pull request")
def pipeline_evaluates(pull_request: dict[str, str], evaluation: dict[str, Verdict]) -> None:
    evaluation["verdict"] = evaluate(pull_request["author"], pull_request["description"])


@then(parsers.parse('la pull request è "{outcome}"'))
def pull_request_outcome(evaluation: dict[str, Verdict], outcome: str) -> None:
    assert evaluation["verdict"].admitted is ADMITTED_BY_OUTCOME[outcome]
