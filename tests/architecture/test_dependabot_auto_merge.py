"""ADR-integrazione-automatica-degli-aggiornamenti-compatibili-di-dependabot: compatible Dependabot updates go in alone.

Every ecosystem groups patch and minor in one weekly pull request. The dependabot workflow, started by pushes on main,
every hour and by hand, acts with the one-hour token of a GitHub App: it turns on squash auto-merge only for the pull
requests that tools.dependabot_eligibility admits and updates those left behind. The job token only reads, and the App
secrets reach only that workflow.
"""

import re
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parents[2]
GITHUB = REPOSITORY / ".github"
DEPENDABOT_CONFIGURATION = GITHUB / "dependabot.yml"
WORKFLOW = GITHUB / "workflows" / "dependabot.yml"
ORCHESTRATOR = GITHUB / "workflows" / "reusable-dependabot.yml"
ACTION = GITHUB / "actions" / "dependabot-auto-merge" / "action.yml"
GITHUB_APP_ACTION = "actions/create-github-app-token@acaece7d8da19e4b5d04e168913c70a76932682e # v3.5.0"
APP_SECRET = re.compile(r"DEPENDABOT_APP_(ID|PRIVATE_KEY)")
GROUP = "    groups:\n      minor-patch:\n        update-types: [minor, patch]\n"
ECOSYSTEM = "  - package-ecosystem:"
WORKFLOW_TRIGGERS = ("  push:\n    branches: [main]\n", "  schedule:\n    - cron:", "  workflow_dispatch:")
ORCHESTRATOR_JOB = "  integrazione:\n    name: integrazione\n"
READ_ONLY_JOB = "    permissions:\n      contents: read\n    steps:"
ACTION_STEPS = (
    GITHUB_APP_ACTION,
    "uv run python -m tools.dependabot_eligibility",
    'if [ "${verdict}" != "ammessa" ]; then\n            continue',
    "--auto --squash",
    "/update-branch",
    "GH_TOKEN: ${{ steps.token.outputs.token }}",
)
OTHER_MERGE_METHODS = ("--merge", "--rebase", "--admin")


def configuration_violations(configuration: str) -> list[str]:
    ecosystems = configuration.split(ECOSYSTEM)[1:]
    return [
        f"l'ecosistema{ecosystem.splitlines()[0]} raggruppa patch e minor nel gruppo minor-patch"
        for ecosystem in ecosystems
        if GROUP not in ecosystem
    ]


def workflow_violations(workflow: str) -> list[str]:
    found = [
        f"il flusso dependabot parte su «{trigger.strip()}»" for trigger in WORKFLOW_TRIGGERS if trigger not in workflow
    ]
    if "cancel-in-progress: false" not in workflow:
        found.append("il flusso dependabot non cancella l'esecuzione in corso")
    return found


def orchestrator_violations(orchestrator: str) -> list[str]:
    found = []
    if ORCHESTRATOR_JOB not in orchestrator or READ_ONLY_JOB not in orchestrator:
        found.append("il job integrazione ha solo il permesso contents: read")
    if re.search(r"^\s*(- )?run:", orchestrator, re.MULTILINE):
        found.append("l'orchestratore non ha comandi run:")
    return found


def run_block(action: str) -> str:
    return action.split("      run: |", 1)[1] if "      run: |" in action else ""


def action_violations(action: str) -> list[str]:
    found = [f"l'azione dependabot-auto-merge contiene «{step}»" for step in ACTION_STEPS if step not in action]
    commands = run_block(action)
    if "${{" in commands:
        found.append("i valori arrivano ai comandi via env:, mai interpolati")
    found.extend(
        f"l'azione integra solo per squash, non con {method}" for method in OTHER_MERGE_METHODS if method in action
    )
    return found


def files_with_app_secrets() -> list[Path]:
    return [
        path
        for path in sorted(GITHUB.rglob("*.yml"))
        if APP_SECRET.search(path.read_text(encoding="utf-8")) is not None
    ]


CONFORMING_CONFIGURATION = (
    f"updates:\n{ECOSYSTEM} uv\n    schedule:\n      interval: weekly\n{GROUP}"
    f"{ECOSYSTEM} npm\n    schedule:\n      interval: weekly\n{GROUP}"
)
VIOLATING_CONFIGURATIONS = [
    CONFORMING_CONFIGURATION.replace(GROUP, "", 1),
    CONFORMING_CONFIGURATION.replace("[minor, patch]", "[major, minor, patch]", 1),
]
CONFORMING_WORKFLOW = "on:\n" + "".join(f"{trigger}\n" for trigger in WORKFLOW_TRIGGERS) + "cancel-in-progress: false\n"
VIOLATING_WORKFLOWS = [
    *(CONFORMING_WORKFLOW.replace(trigger, "") for trigger in WORKFLOW_TRIGGERS),
    CONFORMING_WORKFLOW.replace("cancel-in-progress: false", "cancel-in-progress: true"),
]
CONFORMING_ORCHESTRATOR = f"jobs:\n{ORCHESTRATOR_JOB}    runs-on: ubuntu-24.04\n{READ_ONLY_JOB}\n      - uses: x\n"
VIOLATING_ORCHESTRATORS = [
    CONFORMING_ORCHESTRATOR.replace("contents: read", "contents: write"),
    CONFORMING_ORCHESTRATOR.replace("contents: read\n", "contents: read\n      pull-requests: write\n"),
    CONFORMING_ORCHESTRATOR + "      - run: gh pr merge 1 --auto --squash\n",
]
CONFORMING_ACTION = (
    f"    - uses: {GITHUB_APP_ACTION}\n"
    "      env:\n        GH_TOKEN: ${{ steps.token.outputs.token }}\n      run: |\n"
    '        verdict="$(uv run python -m tools.dependabot_eligibility author)"\n'
    '        if [ "${verdict}" != "ammessa" ]; then\n            continue\n        fi\n'
    "        gh pr merge 1 --auto --squash\n"
    "        gh api -X PUT repos/owner/name/pulls/1/update-branch\n"
)
VIOLATING_ACTIONS = [
    *(CONFORMING_ACTION.replace(step, "") for step in ACTION_STEPS),
    CONFORMING_ACTION.replace("--auto --squash", "--auto --squash --admin"),
    CONFORMING_ACTION.replace("--auto --squash", "--auto --squash\n        gh pr merge 1 --merge"),
    CONFORMING_ACTION + "        echo ${{ github.event.pull_request.title }}\n",
]


@pytest.mark.parametrize("configuration", VIOLATING_CONFIGURATIONS)
def test_each_configuration_rule_catches_its_violation(configuration: str) -> None:
    assert configuration_violations(configuration)


@pytest.mark.parametrize("workflow", VIOLATING_WORKFLOWS)
def test_each_workflow_rule_catches_its_violation(workflow: str) -> None:
    assert workflow_violations(workflow)


@pytest.mark.parametrize("orchestrator", VIOLATING_ORCHESTRATORS)
def test_each_orchestrator_rule_catches_its_violation(orchestrator: str) -> None:
    assert orchestrator_violations(orchestrator)


@pytest.mark.parametrize("action", VIOLATING_ACTIONS)
def test_each_action_rule_catches_its_violation(action: str) -> None:
    assert action_violations(action)


def test_conforming_examples_break_no_rule() -> None:
    assert configuration_violations(CONFORMING_CONFIGURATION) == []
    assert workflow_violations(CONFORMING_WORKFLOW) == []
    assert orchestrator_violations(CONFORMING_ORCHESTRATOR) == []
    assert action_violations(CONFORMING_ACTION) == []


def test_adr_integrazione_automatica_every_ecosystem_groups_patch_and_minor() -> None:
    configuration = DEPENDABOT_CONFIGURATION.read_text(encoding="utf-8")

    assert configuration.count(ECOSYSTEM) == 5
    assert configuration_violations(configuration) == []


def test_adr_integrazione_automatica_the_workflow_runs_on_main_every_hour_and_by_hand() -> None:
    assert workflow_violations(WORKFLOW.read_text(encoding="utf-8")) == []


def test_adr_integrazione_automatica_the_job_token_only_reads() -> None:
    assert orchestrator_violations(ORCHESTRATOR.read_text(encoding="utf-8")) == []


def test_adr_integrazione_automatica_only_admitted_pull_requests_get_squash_auto_merge_with_the_app_token() -> None:
    assert action_violations(ACTION.read_text(encoding="utf-8")) == []


def test_adr_integrazione_automatica_the_app_secrets_reach_only_the_dependabot_workflow() -> None:
    assert files_with_app_secrets() == [WORKFLOW, ORCHESTRATOR]
