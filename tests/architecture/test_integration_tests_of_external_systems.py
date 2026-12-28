"""ADR-test-di-integrazione-degli-adapter-di-sistemi-esterni: every outbound folder of an external system has its
integration tests against the real technology, marked integration and run by the pipeline at every pull request; only
the adapters that work inside the process are exempt. The mail server the SMTP tests need is a service container of the
job test, pinned by digest as PostgreSQL.
"""

import re
from pathlib import Path

import pytest

from tests.support.architecture import (
    IN_PROCESS_ADAPTERS,
    OUTBOUND_FOLDER,
    adapters_without_integration_tests,
    repository_integration_tests,
    technology_folders,
)

REPOSITORY = Path(__file__).resolve().parents[2]
QUALITY_WORKFLOW = REPOSITORY / ".github" / "workflows" / "reusable-quality.yml"
PINNED_MAIL_SERVER = re.compile(r"^\s+image: axllent/mailpit:v[0-9.]+@sha256:[0-9a-f]{64}$", flags=re.MULTILINE)
MARKED_TEST = "pytestmark = pytest.mark.integration\ndef test_a(): ...\n"


def test_adr_test_di_integrazione_every_outbound_folder_of_an_external_system_has_integration_tests() -> None:
    missing = adapters_without_integration_tests(technology_folders(), repository_integration_tests())

    assert not missing, "\n".join(violation.describe() for violation in missing)


def test_adr_test_di_integrazione_every_adapter_exempt_as_working_in_the_process_is_an_outbound_folder() -> None:
    outbound = {folder.removeprefix(OUTBOUND_FOLDER) for folder in technology_folders()}

    assert outbound >= IN_PROCESS_ADAPTERS


def test_adr_test_di_integrazione_the_job_test_serves_a_mail_server_pinned_by_digest() -> None:
    assert PINNED_MAIL_SERVER.search(QUALITY_WORKFLOW.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("tests", "missing"),
    [
        ({}, ["adapters/outbound/smtp"]),
        ({"tests/integration/smtp/test_mailer.py": "def test_a(): ...\n"}, ["adapters/outbound/smtp"]),
        ({"tests/integration/smtp/conftest.py": MARKED_TEST}, ["adapters/outbound/smtp"]),
        ({"tests/integration/smtp/test_mailer.py": MARKED_TEST}, []),
        (
            {
                "tests/integration/smtp/test_mailer.py": "class TestMailer:\n    pytestmark = pytest.mark.integration\n"
                "    def test_a(self): ...\n"
            },
            [],
        ),
        (
            {"tests/integration/hyperliquid/test_a.py": "import autotrading.adapters.outbound.smtp\n" + MARKED_TEST},
            ["adapters/outbound/smtp"],
        ),
        ({"tests/integration/sources/test_a.py": "import autotrading.adapters.outbound.smtp\n" + MARKED_TEST}, []),
    ],
    ids=[
        "no-test",
        "not-marked",
        "not-a-test-module",
        "marked-module",
        "marked-class",
        "imported-by-the-test-of-another-technology",
        "imported-by-a-test-of-the-sources",
    ],
)
def test_adr_test_di_integrazione_which_tests_prove_a_folder(tests: dict[str, str], missing: list[str]) -> None:
    folders = ["adapters/outbound/smtp", "adapters/outbound/json", "adapters/inbound/api"]

    assert [violation.path for violation in adapters_without_integration_tests(folders, tests)] == missing
