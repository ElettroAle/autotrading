"""ADR-immagini-di-base-aggiornate-alla-glibc-corretta: the Chainguard base images carry the corrected packages.

CVE-2026-136270 (glibc 2.44-r32) is fixed from 2.44-r34, CVE-2026-143945 (Node.js 26.15.0) from 26.15.1 and
CVE-2026-144684 (npm 12.2.3-r5) from 12.2.3-r6 (Bug 856), and the rebuilt Chainguard images carry them: the fix is a
new digest, never an exception in .trivyignore (ADR-eccezioni-delle-vulnerabilita-dell-immagine-con-scadenza). Build
and final stages move together, so every stage of the same image and tag is pinned to the same digest and what is built
in one runs on the same version of the other.
"""

import re
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parents[2]
DOCKERFILE = REPOSITORY / "Dockerfile"
EXCEPTIONS = REPOSITORY / ".trivyignore"
GLIBC_VULNERABILITY = "CVE-2026-136270"
NPM_VULNERABILITY = "CVE-2026-144684"
FIXED_VULNERABILITIES = (GLIBC_VULNERABILITY, "CVE-2026-143945", NPM_VULNERABILITY)
# The digests of python and node, latest and latest-dev, with glibc 2.44-r32, read from the registry on 19 December
# 2026.
VULNERABLE_PYTHON = "sha256:132d5a4bcae283946e429b5f727acd8e13188c56d8cc0dc86a9c4e4c7be50797"
VULNERABLE_PYTHON_DEV = "sha256:4ce2a816a359b0fd231a23361edaa15284143d2209bfc3e85ea4fca8a4dfc8d5"
VULNERABLE_NODE = "sha256:9dc5ff4dd05c4b3ad436b0a921b13d957207bfd2aa23df1d6d601061e2ff738c"
VULNERABLE_NODE_DEV = "sha256:65428e284b17f48a339a47c966284b8be0cb905bda9e4fd10e39df62047510e9"
# The digests of node, latest and latest-dev, with npm 12.2.3-r5, read from the registry on 26 December 2026.
VULNERABLE_NPM_NODE = "sha256:cea8f53ea13b69521f845cf988e06b21c7b29ec7873e4d130706b6541c18b094"
VULNERABLE_NPM_NODE_DEV = "sha256:793839bf7868141518e05e3db1471683eb40e10df1f6c026253bffb5a75253e1"
VULNERABLE_GLIBC = f"la glibc 2.44-r32 vulnerabile a {GLIBC_VULNERABILITY}"
VULNERABLE_NPM = f"npm 12.2.3-r5 vulnerabile a {NPM_VULNERABILITY}"
VULNERABLE_DIGESTS = {
    VULNERABLE_PYTHON: VULNERABLE_GLIBC,
    VULNERABLE_PYTHON_DEV: VULNERABLE_GLIBC,
    VULNERABLE_NODE: VULNERABLE_GLIBC,
    VULNERABLE_NODE_DEV: VULNERABLE_GLIBC,
    VULNERABLE_NPM_NODE: VULNERABLE_NPM,
    VULNERABLE_NPM_NODE_DEV: VULNERABLE_NPM,
}
CHAINGUARD_STAGE = re.compile(
    r"^FROM cgr\.dev/chainguard/(?P<image>[^:@\s]+):(?P<tag>[^@\s]+)(?:@(?P<digest>\S+))?", re.MULTILINE
)
PINNED_DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")


def dockerfile_violations(dockerfile: str) -> list[str]:
    """The broken rules of the Chainguard stages of the Dockerfile."""
    found: list[str] = []
    digests_by_image: dict[str, set[str]] = {}
    for stage in CHAINGUARD_STAGE.finditer(dockerfile):
        image, digest = f"{stage['image']}:{stage['tag']}", stage["digest"] or ""
        if not PINNED_DIGEST.match(digest):
            found.append(f"{image}: ogni immagine Chainguard di base è fissata per digest (ADR 0006)")
            continue
        if digest in VULNERABLE_DIGESTS:
            found.append(f"{image}@{digest}: digest con {VULNERABLE_DIGESTS[digest]}")
        digests_by_image.setdefault(image, set()).add(digest)
    found.extend(
        f"{image}: tutte le fasi della stessa immagine e dello stesso tag hanno lo stesso digest"
        for image, digests in digests_by_image.items()
        if len(digests) > 1
    )
    return found


def exceptions_violations(content: str) -> list[str]:
    """The fixed vulnerabilities are never accepted as exceptions: their fix is in the base images."""
    entries = [line.strip() for line in content.splitlines()]
    return [
        f"{vulnerability}: corretta nell'immagine base, non è un'eccezione"
        for vulnerability in FIXED_VULNERABILITIES
        if any(entry.startswith(vulnerability) for entry in entries)
    ]


CORRECTED = "sha256:" + "1" * 64
CORRECTED_DEV = "sha256:" + "2" * 64
CORRECTED_NODE = "sha256:" + "3" * 64
CORRECTED_NODE_DEV = "sha256:" + "5" * 64
CONFORMING_DOCKERFILE = f"""FROM cgr.dev/chainguard/python:latest-dev@{CORRECTED_DEV} AS build
FROM cgr.dev/chainguard/python:latest-dev@{CORRECTED_DEV} AS forecaster-build
FROM cgr.dev/chainguard/python:latest@{CORRECTED} AS forecaster
FROM cgr.dev/chainguard/node:latest-dev@{CORRECTED_NODE_DEV} AS dashboard-build
FROM cgr.dev/chainguard/node:latest@{CORRECTED_NODE} AS dashboard
FROM cgr.dev/chainguard/python:latest@{CORRECTED}
"""
VIOLATING_DOCKERFILES = [
    CONFORMING_DOCKERFILE.replace(f"latest@{CORRECTED} AS", "latest AS"),
    CONFORMING_DOCKERFILE.replace(f"node:latest@{CORRECTED_NODE}", "node:latest"),
    CONFORMING_DOCKERFILE.replace(f"latest@{CORRECTED} AS", f"latest@{VULNERABLE_PYTHON} AS"),
    CONFORMING_DOCKERFILE.replace(
        f"latest-dev@{CORRECTED_DEV} AS build", f"latest-dev@{VULNERABLE_PYTHON_DEV} AS build"
    ),
    CONFORMING_DOCKERFILE.replace(CORRECTED_NODE, VULNERABLE_NODE),
    CONFORMING_DOCKERFILE.replace(CORRECTED_NODE_DEV, VULNERABLE_NODE_DEV),
    CONFORMING_DOCKERFILE.replace(CORRECTED_NODE, VULNERABLE_NPM_NODE),
    CONFORMING_DOCKERFILE.replace(CORRECTED_NODE_DEV, VULNERABLE_NPM_NODE_DEV),
    CONFORMING_DOCKERFILE.replace(f"latest@{CORRECTED}\n", f"latest@sha256:{'4' * 64}\n"),
    CONFORMING_DOCKERFILE + f"FROM cgr.dev/chainguard/node:latest@sha256:{'6' * 64} AS other\n",
]


@pytest.mark.parametrize("dockerfile", VIOLATING_DOCKERFILES)
def test_each_base_image_rule_catches_its_violation(dockerfile: str) -> None:
    assert dockerfile_violations(dockerfile)


def test_a_conforming_dockerfile_breaks_no_rule() -> None:
    assert dockerfile_violations(CONFORMING_DOCKERFILE) == []


@pytest.mark.parametrize("vulnerability", FIXED_VULNERABILITIES)
def test_an_exception_for_a_fixed_vulnerability_is_a_violation(vulnerability: str) -> None:
    assert exceptions_violations(f"# Aggiunta il 2026-12-19. Motivo.\n{vulnerability} exp:2026-12-30\n")


def test_exceptions_without_the_fixed_vulnerabilities_break_no_rule() -> None:
    assert exceptions_violations("# Aggiunta il 2026-12-19. Motivo.\nCVE-2026-0001 exp:2026-12-30\n") == []


def test_the_base_images_carry_the_corrected_glibc() -> None:
    assert dockerfile_violations(DOCKERFILE.read_text(encoding="utf-8")) == []


def test_the_fixed_vulnerabilities_are_not_exceptions_of_the_image() -> None:
    assert exceptions_violations(EXCEPTIONS.read_text(encoding="utf-8")) == []
