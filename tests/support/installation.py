"""The configuration an installation gives each service, with the secrets as files, as on the machine."""

import base64
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from secrets import token_hex

from nacl.public import PrivateKey
from sqlalchemy import create_engine

from autotrading.adapters.outbound.hyperliquid.composition import (
    HyperliquidAdaptersOfInstallation,
    hyperliquid_adapters,
)
from autotrading.adapters.outbound.libsodium.opener import SodiumCredentialOpenerAdapter
from autotrading.adapters.outbound.libsodium.provider_key_opener import SodiumProviderKeyOpenerAdapter
from autotrading.adapters.outbound.libsodium.source_secrets_opener import SodiumSourceSecretsOpenerAdapter
from autotrading.application.sources.list_sources import SourceSystems
from autotrading.bootstrap import WorkerCycle, cycle_of, source_systems
from autotrading.domain.notifications.agent_message_limit import AgentMessageLimit
from autotrading.domain.orders.simulation.simulated_execution import SimulatedExecution
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.notification_link import FakeNotificationLinkAdapter
from tests.fakes.outbox import InMemoryOutboxAdapter
from tests.fakes.price_forecaster import FakePriceForecasterAdapter

# Generated per run, as prepare-installation.sh generates it per machine.
WORKER_TOKEN = token_hex(16)
SIMULATION = SimulatedExecution(Slippage.percent(Decimal("0.1")))


def _secret(secrets: Path, name: str, content: str) -> str:
    location = secrets / name
    location.write_text(content, encoding="utf-8")
    return str(location)


def _database(secrets: Path) -> dict[str, str]:
    return {
        "APP_ENVIRONMENT": "dev",
        "DATABASE_HOST": "postgres",
        "DATABASE_NAME": "autotrading",
        "DATABASE_USER": "autotrading_app",
        "DATABASE_PASSWORD_FILE": _secret(secrets, "postgres_app_password", "unit-only\n"),
        "WORKER_TOKEN_FILE": _secret(secrets, "worker_token", f"{WORKER_TOKEN}\n"),
    }


def installation_configuration(secrets: Path, **overrides: str) -> dict[str, str]:
    """What the API receives: the public key of the credentials and the address of the worker."""
    public_key = base64.b64encode(bytes(PrivateKey.generate().public_key)).decode()
    configuration = _database(secrets) | {
        "APP_VERSION": "1.0.0",
        "CREDENTIALS_PUBLIC_KEY_FILE": _secret(secrets, "credentials_public_key", public_key),
        "WORKER_URL": "http://worker:8000",
        # The API lists the sources as their adapters declare themselves, the forecaster among them (R4.1.1).
        "FORECASTER_URL": "http://forecaster:8000",
    }
    return configuration | overrides


def worker_configuration(secrets: Path, **overrides: str) -> dict[str, str]:
    """What the worker receives: the private key of the credentials, which the API never does."""
    key = base64.b64encode(bytes(PrivateKey.generate())).decode()
    configuration = _database(secrets) | {
        "CREDENTIALS_PRIVATE_KEY_FILE": _secret(secrets, "credentials_private_key_v1", key),
        "FORECASTER_URL": "http://forecaster:8000",
    }
    return configuration | overrides


def dev_installation_on_testnet() -> tuple[str, HyperliquidAdaptersOfInstallation, SourceSystems, SimulatedExecution]:
    """The dev installation with Hyperliquid and Hyperliquid Testnet, the adapters of the sources and the engine of the
    simulated exchange, as bootstrap hands them to the use cases (R2.3.11, R4.1.1, R6.3.2)."""
    hyperliquid = hyperliquid_adapters()
    return "dev", hyperliquid, source_systems(hyperliquid, FakePriceForecasterAdapter()), SIMULATION


def api_installation_on_testnet() -> tuple[
    str, HyperliquidAdaptersOfInstallation, SourceSystems, SimulatedExecution, AgentMessageLimit
]:
    """The dev installation on the testnet as bootstrap hands it to the use cases of the API, without the setting of the
    messages of an agent (R6.6.2)."""
    return (*dev_installation_on_testnet(), AgentMessageLimit.default())


def cycles_of_installation(opener: SodiumCredentialOpenerAdapter) -> Callable[[TenantId], WorkerCycle]:
    """The cycles of the worker of an installation dev on the testnet, on a database that is never reached."""
    environment, hyperliquid, _, simulation = dev_installation_on_testnet()
    return cycle_of(
        create_engine("sqlite://"),
        (opener, SodiumProviderKeyOpenerAdapter({}), SodiumSourceSecretsOpenerAdapter({})),
        (environment, Slippage.default(), hyperliquid, simulation),
        (InMemoryOutboxAdapter(), FakeNotificationLinkAdapter()),
        ({}, FakePriceForecasterAdapter()),
    )


def worker_cycles_of_installation(
    opener: SodiumCredentialOpenerAdapter,
) -> tuple[Callable[[TenantId], WorkerCycle], SourceSystems, SodiumSourceSecretsOpenerAdapter]:
    """The cycles of the worker of an installation dev on the testnet with what the trial of a source reads: the
    adapters of the sources and the opener of their secrets (R6.3.1)."""
    _, _, systems, _ = dev_installation_on_testnet()
    return cycles_of_installation(opener), systems, SodiumSourceSecretsOpenerAdapter({})
