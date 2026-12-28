"""libsodium for real: the sealers of the API and the openers of the worker, composed from key files as the installation
mounts them (ADR 0007). What a sealer seals its opener opens; another tenant or another key opens nothing (ADR
test-di-integrazione-degli-adapter-di-sistemi-esterni).
"""

import base64
from dataclasses import replace
from pathlib import Path

import pytest
from nacl.public import PrivateKey

from autotrading.adapters.configuration.source import ConfigurationSource
from autotrading.adapters.outbound.libsodium.composition import (
    OpenersOfInstallation,
    SealersOfTenant,
    libsodium_opening_adapters,
    libsodium_sealing_adapters,
)
from autotrading.application.accounts.errors import CredentialsNotOpenedError
from autotrading.application.agent.errors import ProviderKeyNotOpenedError
from autotrading.application.notifications.errors import MailPasswordNotOpenedError
from autotrading.application.sources.errors import SourceSecretsNotOpenedError
from autotrading.domain.agent.provider_name import ProviderName
from autotrading.domain.agent.registered_provider_key import RegisteredProviderKey
from autotrading.domain.sources.source_credentials import SourceCredentials
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.support.accounts import an_account
from tests.support.credentials import hyperliquid_credentials
from tests.support.provider_key import api_key_of

pytestmark = pytest.mark.integration

CREDENTIALS = hyperliquid_credentials("0x" + "a" * 40, "0x" + "b" * 64)
PROVIDER_KEY = api_key_of("sk-integration-only")
OPENROUTER = ProviderName("openrouter")
SOURCE_ADAPTER = "LunarCrush"
SOURCE_SECRETS = {"api_key": "LC-INTEGRATION-ONLY"}
MAIL_PASSWORD = "integration-only"  # noqa: S105 - a made-up password of a test


def _key_file(folder: Path, name: str, key: bytes) -> str:
    location = folder / name
    location.write_text(base64.b64encode(key).decode(), encoding="utf-8")
    return str(location)


def _sealers(folder: Path, key: PrivateKey) -> SealersOfTenant:
    public = _key_file(folder, "credentials_public_key", bytes(key.public_key))
    return libsodium_sealing_adapters(ConfigurationSource({"CREDENTIALS_PUBLIC_KEY_FILE": public}))


def _openers(folder: Path, key: PrivateKey) -> OpenersOfInstallation:
    private = _key_file(folder, "credentials_private_key", bytes(key))
    return libsodium_opening_adapters(ConfigurationSource({"CREDENTIALS_PRIVATE_KEY_FILE": private}))


@pytest.fixture
def key() -> PrivateKey:
    return PrivateKey.generate()


@pytest.fixture
def sealers(tmp_path: Path, key: PrivateKey) -> SealersOfTenant:
    return _sealers(tmp_path, key)


@pytest.fixture
def openers(tmp_path: Path, key: PrivateKey) -> OpenersOfInstallation:
    return _openers(tmp_path, key)


@pytest.fixture
def other_openers(tmp_path: Path) -> OpenersOfInstallation:
    folder = tmp_path / "other"
    folder.mkdir()
    return _openers(folder, PrivateKey.generate())


def test_the_credentials_of_an_account_sealed_by_the_api_are_opened_by_the_worker(
    sealers: SealersOfTenant, openers: OpenersOfInstallation
) -> None:
    tenant_id = TenantId.new()
    account = an_account(tenant_id)
    sealed = sealers[0](tenant_id).seal(account.id, CREDENTIALS)

    assert openers[0].open(replace(account, credentials=sealed)) == CREDENTIALS


def test_the_credentials_of_an_account_are_opened_neither_for_another_tenant_nor_with_another_key(
    sealers: SealersOfTenant, openers: OpenersOfInstallation, other_openers: OpenersOfInstallation
) -> None:
    tenant_id = TenantId.new()
    account = an_account(tenant_id)
    sealed = sealers[0](tenant_id).seal(account.id, CREDENTIALS)

    with pytest.raises(CredentialsNotOpenedError):
        openers[0].open(replace(account, tenant_id=TenantId.new(), credentials=sealed))
    with pytest.raises(CredentialsNotOpenedError):
        other_openers[0].open(replace(account, credentials=sealed))


def test_the_key_of_a_provider_is_opened_only_for_its_tenant_and_with_its_key(
    sealers: SealersOfTenant, openers: OpenersOfInstallation, other_openers: OpenersOfInstallation
) -> None:
    tenant_id = TenantId.new()
    sealed = sealers[1](tenant_id).seal(OPENROUTER, PROVIDER_KEY)

    assert openers[1].open(RegisteredProviderKey(tenant_id, OPENROUTER, sealed)) == PROVIDER_KEY
    with pytest.raises(ProviderKeyNotOpenedError):
        openers[1].open(RegisteredProviderKey(TenantId.new(), OPENROUTER, sealed))
    with pytest.raises(ProviderKeyNotOpenedError):
        other_openers[1].open(RegisteredProviderKey(tenant_id, OPENROUTER, sealed))


def test_the_password_of_a_mail_server_is_opened_only_for_its_tenant_and_with_its_key(
    sealers: SealersOfTenant, openers: OpenersOfInstallation, other_openers: OpenersOfInstallation
) -> None:
    tenant_id = TenantId.new()
    sealed = sealers[2](tenant_id).seal(MAIL_PASSWORD)

    assert openers[2](tenant_id).open(sealed) == MAIL_PASSWORD
    with pytest.raises(MailPasswordNotOpenedError):
        openers[2](TenantId.new()).open(sealed)
    with pytest.raises(MailPasswordNotOpenedError):
        other_openers[2](tenant_id).open(sealed)


def test_the_secrets_of_a_source_are_opened_only_for_its_tenant_and_with_its_key(
    sealers: SealersOfTenant, openers: OpenersOfInstallation, other_openers: OpenersOfInstallation
) -> None:
    tenant_id = TenantId.new()
    sealed = sealers[3](tenant_id).seal(SOURCE_ADAPTER, SOURCE_SECRETS)

    assert openers[3].open(SourceCredentials(tenant_id, SOURCE_ADAPTER, {}, sealed)) == SOURCE_SECRETS
    with pytest.raises(SourceSecretsNotOpenedError):
        openers[3].open(SourceCredentials(TenantId.new(), SOURCE_ADAPTER, {}, sealed))
    with pytest.raises(SourceSecretsNotOpenedError):
        other_openers[3].open(SourceCredentials(tenant_id, SOURCE_ADAPTER, {}, sealed))
