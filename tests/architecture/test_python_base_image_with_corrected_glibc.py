"""ADR-immagine-python-di-base-aggiornata-alla-glibc-corretta: the Python base image carries the corrected glibc.

CVE-2026-136270 (glibc 2.44-r32) is fixed from 2.44-r34 and the rebuilt Chainguard images carry it: the fix is a new
digest, never an exception in .trivyignore. Build and final stages move together, so every stage of the same tag is
pinned to the same digest and the .venv built in one runs on the same Python of the other.
"""

import re
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parents[2]
DOCKERFILE = REPOSITORY / "Dockerfile"
EXCEPTIONS = REPOSITORY / ".trivyignore"
FIXED_VULNERABILITY = "CVE-2026-136270"
# The digests of latest and latest-dev with glibc 2.44-r32, read from the registry on 19 December 2026.
VULNERABLE_DIGESTS = frozenset(
    {
        "sha256:132d5a4bcae283946e429b5f727acd8e13188c56d8cc0dc86a9c4e4c7be50797",
        "sha256:4ce2a816a359b0fd231a23361edaa15284143d2209bfc3e85ea4fca8a4dfc8d5",
    }
)
PYTHON_STAGE = re.compile(r"^FROM cgr\.dev/chainguard/python:(?P<tag>[^@\s]+)(?:@(?P<digest>\S+))?", re.MULTILINE)
PINNED_DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")


def dockerfile_violations(dockerfile: str) -> list[str]:
    """The broken rules of the Python stages of the Dockerfile."""
    found: list[str] = []
    digests_by_tag: dict[str, set[str]] = {}
    for stage in PYTHON_STAGE.finditer(dockerfile):
        tag, digest = stage["tag"], stage["digest"] or ""
        if not PINNED_DIGEST.match(digest):
            found.append(f"python:{tag}: ogni immagine Python di base è fissata per digest (ADR 0006)")
            continue
        if digest in VULNERABLE_DIGESTS:
            found.append(f"python:{tag}@{digest}: digest con la glibc 2.44-r32 vulnerabile a {FIXED_VULNERABILITY}")
        digests_by_tag.setdefault(tag, set()).add(digest)
    found.extend(
        f"python:{tag}: tutte le fasi dello stesso tag hanno lo stesso digest"
        for tag, digests in digests_by_tag.items()
        if len(digests) > 1
    )
    return found


def exceptions_violations(content: str) -> list[str]:
    """The fixed vulnerability is never accepted as an exception: its fix is in the base image."""
    excepted = [line for line in content.splitlines() if line.strip().startswith(FIXED_VULNERABILITY)]
    return [f"{FIXED_VULNERABILITY}: corretta nell'immagine base, non è un'eccezione"] if excepted else []


CORRECTED = "sha256:" + "1" * 64
CORRECTED_DEV = "sha256:" + "2" * 64
CONFORMING_DOCKERFILE = f"""FROM cgr.dev/chainguard/python:latest-dev@{CORRECTED_DEV} AS build
FROM cgr.dev/chainguard/python:latest-dev@{CORRECTED_DEV} AS forecaster-build
FROM cgr.dev/chainguard/python:latest@{CORRECTED} AS forecaster
FROM cgr.dev/chainguard/node:latest@sha256:{"3" * 64} AS dashboard
FROM cgr.dev/chainguard/python:latest@{CORRECTED}
"""
VIOLATING_DOCKERFILES = [
    CONFORMING_DOCKERFILE.replace(f"latest@{CORRECTED} AS", "latest AS"),
    CONFORMING_DOCKERFILE.replace(f"latest@{CORRECTED} AS", f"latest@{min(VULNERABLE_DIGESTS)} AS"),
    CONFORMING_DOCKERFILE.replace(
        f"latest-dev@{CORRECTED_DEV} AS build", f"latest-dev@{max(VULNERABLE_DIGESTS)} AS build"
    ),
    CONFORMING_DOCKERFILE.replace(f"latest@{CORRECTED}\n", f"latest@sha256:{'4' * 64}\n"),
]


@pytest.mark.parametrize("dockerfile", VIOLATING_DOCKERFILES)
def test_each_base_image_rule_catches_its_violation(dockerfile: str) -> None:
    assert dockerfile_violations(dockerfile)


def test_a_conforming_dockerfile_breaks_no_rule() -> None:
    assert dockerfile_violations(CONFORMING_DOCKERFILE) == []


def test_an_exception_for_the_fixed_vulnerability_is_a_violation() -> None:
    assert exceptions_violations(f"# Aggiunta il 2026-12-19. Motivo.\n{FIXED_VULNERABILITY} exp:2026-12-30\n")


def test_exceptions_without_the_fixed_vulnerability_break_no_rule() -> None:
    assert exceptions_violations("# Aggiunta il 2026-12-19. Motivo.\nCVE-2026-0001 exp:2026-12-30\n") == []


def test_the_python_base_images_carry_the_corrected_glibc() -> None:
    assert dockerfile_violations(DOCKERFILE.read_text(encoding="utf-8")) == []


def test_the_fixed_vulnerability_is_not_an_exception_of_the_image() -> None:
    assert exceptions_violations(EXCEPTIONS.read_text(encoding="utf-8")) == []
