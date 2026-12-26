import io

import pytest

from tools.dependabot_eligibility import (
    DEPENDABOT,
    DependencyUpdate,
    evaluate,
    main,
    stable_release,
    updates_in,
)

SINGLE = "Bumps [httpx](https://github.com/encode/httpx) from 0.28.1 to 0.29.0.\n"
GROUP = (
    "Bumps the minor-patch group in /dashboard with 2 updates: [vite](https://x/vite) and [prettier](https://x/p).\n"
    "\n"
    "Updates `vite` from 7.1.2 to 7.2.0\n"
    "<details>\n"
    "<summary>Release notes</summary>\n"
    "Bumps [esbuild](https://x/esbuild) from 0.25.0 to 1.0.0.\n"
    "<details><summary>Nested</summary>\n"
    "Updates `rollup` from 4.0.0 to 5.0.0\n"
    "</details>\n"
    "Updates `postcss` from 8.0.0 to 9.0.0\n"
    "</details>\n"
    "\n"
    "Updates `prettier` from 3.10.1 to 3.10.3\r\n"
)


@pytest.mark.parametrize(
    ("version", "release"),
    [("3.10.1", (3, 10, 1)), ("v8.4.0", (8, 4, 0)), ("0.17", (0, 17)), ("2", (2,))],
)
def test_reads_the_numbers_of_a_stable_version(version: str, release: tuple[int, ...]) -> None:
    assert stable_release(version) == release


@pytest.mark.parametrize("version", ["0.67b2", "2.0.0-rc.1", "6f1b4c2", "`1234567`", "3.12-slim", "", "1..2", "V1.0"])
def test_a_version_with_non_numeric_parts_is_not_stable(version: str) -> None:
    assert stable_release(version) is None


@pytest.mark.parametrize(
    ("current", "target"),
    [("3.10.1", "3.10.3"), ("3.10.1", "3.11.0"), ("v8.4.0", "v8.5.1"), ("0.17.4", "0.17.7"), ("1", "1.2")],
)
def test_an_update_within_the_compatible_part_is_compatible(current: str, target: str) -> None:
    assert DependencyUpdate("dependency", current, target).compatible


@pytest.mark.parametrize(
    ("current", "target"),
    [
        ("9.39.5", "10.0.1"),
        ("0.28.1", "0.29.0"),
        ("0.9.0", "1.0.0"),
        ("0.66b2", "0.67b2"),
        ("2.0.0", "2.0.1-rc.1"),
        ("6f1b4c2", "9a3e7d1"),
        ("`1234567`", "`2345678`"),
    ],
)
def test_an_update_across_the_compatible_part_or_unstable_is_not_compatible(current: str, target: str) -> None:
    assert not DependencyUpdate("dependency", current, target).compatible


def test_recognizes_the_update_of_a_single_pull_request() -> None:
    assert updates_in(SINGLE) == (DependencyUpdate("httpx", "0.28.1", "0.29.0"),)


def test_recognizes_a_single_update_without_a_link() -> None:
    description = "Bumps chainguard/python from `6f1b4c2` to `9a3e7d1`.\n"

    assert updates_in(description) == (DependencyUpdate("chainguard/python", "`6f1b4c2`", "`9a3e7d1`"),)


def test_recognizes_every_update_of_a_group_outside_the_release_notes() -> None:
    assert updates_in(GROUP) == (
        DependencyUpdate("vite", "7.1.2", "7.2.0"),
        DependencyUpdate("prettier", "3.10.1", "3.10.3"),
    )


@pytest.mark.parametrize(
    "description",
    [
        "",
        "Bumps the minor-patch group with 2 updates: [ruff](https://x/ruff) and [mypy](https://x/mypy).",
        "Updates the requirements on [ruff](https://x/ruff) to permit the latest version.",
        "  Bumps [ruff](https://x/ruff) from 0.17.4 to 0.17.7 and more.",
        "> Updates `ruff` from 0.17.4 to 0.17.7",
    ],
)
def test_recognizes_nothing_in_other_lines(description: str) -> None:
    assert updates_in(description) == ()


def test_admits_a_dependabot_pull_request_with_only_compatible_updates() -> None:
    verdict = evaluate(DEPENDABOT, "Bumps [ruff](https://x/ruff) from 0.17.4 to 0.17.7.")

    assert verdict.admitted
    assert verdict.reason == ""


def test_leaves_by_hand_a_pull_request_of_another_author() -> None:
    verdict = evaluate("persona-del-progetto", "Bumps [ruff](https://x/ruff) from 0.17.4 to 0.17.7.")

    assert not verdict.admitted
    assert "persona-del-progetto" in verdict.reason


def test_leaves_by_hand_a_pull_request_without_recognized_updates() -> None:
    verdict = evaluate(DEPENDABOT, "Updates the requirements on [ruff](https://x/ruff) to permit the latest version.")

    assert not verdict.admitted
    assert "nessun aggiornamento riconosciuto" in verdict.reason


def test_leaves_by_hand_a_group_with_an_incompatible_update_and_names_it() -> None:
    description = "Updates `ruff` from 0.17.4 to 0.17.7\nUpdates `mypy` from 1.19.0 to 2.5.0\n"

    verdict = evaluate(DEPENDABOT, description)

    assert not verdict.admitted
    assert "mypy da 1.19.0 a 2.5.0" in verdict.reason
    assert "ruff" not in verdict.reason


def test_main_reads_title_and_description_from_stdin_and_prints_the_admission(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("build: Bump ruff from 0.17.4 to 0.17.7\n" + GROUP))

    assert main([DEPENDABOT]) == 0
    assert capsys.readouterr().out == "ammessa\n"


def test_main_prints_by_hand_with_the_reason_without_failing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("build: Bump httpx from 0.28.1 to 0.29.0\n" + SINGLE))

    assert main([DEPENDABOT]) == 0
    assert capsys.readouterr().out == "a mano: aggiornamenti non compatibili: httpx da 0.28.1 a 0.29.0\n"
