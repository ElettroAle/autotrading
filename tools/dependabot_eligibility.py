"""Admission of a Dependabot pull request to automatic integration (R0.5.5).

A pull request is admitted only if Dependabot opened it and every update it carries is compatible: both versions
stable, with the same compatible part (the major from 1 on, otherwise major and minor).
"""

import re
import sys
from dataclasses import dataclass

DEPENDABOT = "dependabot[bot]"
ADMITTED = "ammessa"
BY_HAND = "a mano"

STABLE_VERSION = re.compile(r"v?(?P<numbers>\d+(?:\.\d+)*)")
# The lines Dependabot writes for each update, outside the release notes: single, single without a link, group.
UPDATE_LINES = (
    re.compile(r"Bumps \[(?P<dependency>[^\]]+)\]\([^)\s]*\) from (?P<current>\S+) to (?P<target>\S+)\."),
    re.compile(r"Bumps (?P<dependency>\S+) from (?P<current>\S+) to (?P<target>\S+)\."),
    re.compile(r"Updates `(?P<dependency>[^`]+)` from (?P<current>\S+) to (?P<target>\S+)"),
)
DETAILS_OPENING = "<details>"
DETAILS_CLOSING = "</details>"


def stable_release(version: str) -> tuple[int, ...] | None:
    match = STABLE_VERSION.fullmatch(version)
    if match is None:
        return None
    return tuple(int(number) for number in match["numbers"].split("."))


def compatible_part(release: tuple[int, ...]) -> tuple[int, ...]:
    if release[0] >= 1:
        return release[:1]
    return release[:2]


@dataclass(frozen=True)
class DependencyUpdate:
    dependency: str
    current: str
    target: str

    @property
    def compatible(self) -> bool:
        current = stable_release(self.current)
        target = stable_release(self.target)
        if current is None or target is None:
            return False
        return compatible_part(current) == compatible_part(target)

    def __str__(self) -> str:
        return f"{self.dependency} da {self.current} a {self.target}"


@dataclass(frozen=True)
class Verdict:
    admitted: bool
    reason: str = ""


def update_in_line(line: str) -> DependencyUpdate | None:
    for pattern in UPDATE_LINES:
        match = pattern.fullmatch(line)
        if match is not None:
            return DependencyUpdate(match["dependency"], match["current"], match["target"])
    return None


def lines_outside_release_notes(description: str) -> list[str]:
    outside: list[str] = []
    depth = 0
    for line in description.splitlines():
        if depth == 0:
            outside.append(line.rstrip())
        depth += line.count(DETAILS_OPENING) - line.count(DETAILS_CLOSING)
    return outside


def updates_in(description: str) -> tuple[DependencyUpdate, ...]:
    updates = (update_in_line(line) for line in lines_outside_release_notes(description))
    return tuple(update for update in updates if update is not None)


def evaluate(author: str, description: str) -> Verdict:
    if author != DEPENDABOT:
        return Verdict(admitted=False, reason=f"la pull request non è di Dependabot: l'autore è {author}")
    updates = updates_in(description)
    if not updates:
        return Verdict(admitted=False, reason="nessun aggiornamento riconosciuto nella descrizione")
    incompatible = [str(update) for update in updates if not update.compatible]
    if incompatible:
        return Verdict(admitted=False, reason="aggiornamenti non compatibili: " + ", ".join(incompatible))
    return Verdict(admitted=True)


def main(arguments: list[str]) -> int:
    # Title and description arrive on stdin, never as arguments: they are text written by others.
    verdict = evaluate(arguments[0], sys.stdin.read())
    print(ADMITTED if verdict.admitted else f"{BY_HAND}: {verdict.reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
