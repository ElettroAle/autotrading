"""A mail server for real: the mailer of the worker sends through it with STARTTLS and a login, and the message is read
back from the API of the server; a wrong password is a refused login, a certificate nobody trusts a message not
delivered (ADR invio-dal-server-di-posta-del-tenant, ADR test-di-integrazione-degli-adapter-di-sistemi-esterni).

The server comes from the TEST_MAIL_SERVER_* variables (a service container in CI) and makes its own certificate for
localhost: the test trusts that one certificate, as an installation trusts the authority of its mail server.
"""

import os
import smtplib
import ssl
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from autotrading.adapters.outbound.smtp.composition import smtp_adapters
from autotrading.application.notifications.errors import EmailNotDeliveredError, MailServerRefusedLoginError
from autotrading.domain.notifications.email_address import EmailAddress
from autotrading.domain.notifications.mail_security import MailSecurity
from autotrading.domain.notifications.mail_server import MailServer, MailServerAddress
from autotrading.domain.notifications.outbox_message import EmailMessage
from autotrading.domain.notifications.sealed_mail_password import SealedMailPassword
from autotrading.domain.tenancy.tenant_id import TenantId

pytestmark = pytest.mark.integration

HOST = os.environ.get("TEST_MAIL_SERVER_HOST", "localhost")
PORT = int(os.environ.get("TEST_MAIL_SERVER_PORT", "1025"))
API = f"http://{HOST}:{os.environ.get('TEST_MAIL_SERVER_API_PORT', '8025')}/api/v1"
USERNAME = os.environ.get("TEST_MAIL_SERVER_USER", "autotrading")
PASSWORD = os.environ.get("TEST_MAIL_SERVER_PASSWORD", "integration-only")
SENDER = "notifiche@autotrading.example"
ANNA = EmailAddress.parse("anna@example.com")
TIMEOUT_SECONDS = 10.0
# OpenSSL reads the trusted authorities of the default context from this file.
TRUSTED_AUTHORITIES = "SSL_CERT_FILE"


def _certificate_of_the_server() -> str:
    """The certificate the server presents after STARTTLS, read once without trusting it, to be trusted after."""
    with smtplib.SMTP(HOST, PORT, timeout=TIMEOUT_SECONDS) as connection:
        connection.starttls(context=ssl._create_unverified_context())  # noqa: S323 - read, never trusted, here
        secured = connection.sock
        assert isinstance(secured, ssl.SSLSocket)
        certificate = secured.getpeercert(binary_form=True)
    assert certificate is not None
    return ssl.DER_cert_to_PEM_cert(certificate)


@pytest.fixture
def trusted_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    authorities = tmp_path / "mail-server.pem"
    authorities.write_text(_certificate_of_the_server(), encoding="utf-8")
    monkeypatch.setenv(TRUSTED_AUTHORITIES, str(authorities))


def _server() -> MailServer:
    address = MailServerAddress(HOST, PORT, MailSecurity.STARTTLS, USERNAME, SENDER)
    return MailServer.of(TenantId.new(), address, SealedMailPassword(1, b"sealed"))


def _email() -> EmailMessage:
    return EmailMessage(ANNA, f"Prova di integrazione {uuid4().hex}", "Il flusso alfa ha aperto una posizione.")


def _received(subject: str) -> list[dict[str, object]]:
    answer = httpx.get(f"{API}/search", params={"query": f'subject:"{subject}"'}, timeout=TIMEOUT_SECONDS)
    answer.raise_for_status()
    messages: list[dict[str, object]] = answer.json()["messages"]
    return messages


def _text_of(message: dict[str, object]) -> str:
    answer = httpx.get(f"{API}/message/{message['ID']}", timeout=TIMEOUT_SECONDS)
    answer.raise_for_status()
    text: str = answer.json()["Text"]
    return text


@pytest.mark.usefixtures("trusted_server")
def test_an_email_sent_through_the_mail_server_reaches_it_from_the_sender_to_the_address() -> None:
    email = _email()

    smtp_adapters().send(_server(), PASSWORD, email)

    (received,) = _received(email.subject)
    assert received["From"] == {"Name": "", "Address": SENDER}
    assert received["To"] == [{"Name": "", "Address": ANNA.value}]
    assert received["Username"] == USERNAME
    assert _text_of(received).strip() == email.body


@pytest.mark.usefixtures("trusted_server")
def test_a_wrong_password_is_a_login_refused_by_the_mail_server() -> None:
    email = _email()

    with pytest.raises(MailServerRefusedLoginError):
        smtp_adapters().send(_server(), "wrong-password", email)

    assert _received(email.subject) == []


def test_a_mail_server_whose_certificate_nobody_trusts_never_receives_the_login() -> None:
    email = _email()

    with pytest.raises(EmailNotDeliveredError) as refused:
        smtp_adapters().send(_server(), PASSWORD, email)

    assert isinstance(refused.value.__cause__, ssl.SSLCertVerificationError)
    assert _received(email.subject) == []
