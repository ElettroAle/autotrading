"""The identity provider for real: Entra ID, through the endpoints every tenant of it publishes. The discovery document
and the public keys are read live; a token signed with a key of the test is refused by the real verifier, and an
issuer Entra does not know is an identity provider not available (R0.1.1, ADR 0073, ADR
test-di-integrazione-degli-adapter-di-sistemi-esterni).
"""

import time
from collections.abc import Sequence

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from autotrading.adapters.configuration.source import ConfigurationSource
from autotrading.adapters.outbound.oidc.composition import oidc_adapters
from autotrading.adapters.outbound.oidc.discovery import discovery_url_of, fetch_json, text_of
from autotrading.application.tenancy.errors import IdentityProviderUnavailableError, NotAuthenticatedError

pytestmark = pytest.mark.integration

# The endpoints Entra publishes for the accounts of every organisation: public, no tenant of the platform needed.
ENTRA_ISSUER = "https://login.microsoftonline.com/common/v2.0"
UNKNOWN_ISSUER = "https://login.microsoftonline.com/autotrading-tenant-che-non-esiste.example/v2.0"
ENTRA_ADDRESS = "https://login.microsoftonline.com/"
AUDIENCE = "api://autotrading-integration"
UNPUBLISHED_KEY_ID = "autotrading-key-never-published"
LIFETIME_SECONDS = 600


def _source(issuer: str) -> ConfigurationSource:
    return ConfigurationSource({"AUTH_ISSUER": issuer, "AUTH_AUDIENCE": AUDIENCE})


def _published_key_ids() -> Sequence[str]:
    jwks_uri = text_of(fetch_json(discovery_url_of(ENTRA_ISSUER)), "jwks_uri")
    keys = fetch_json(jwks_uri).get("keys")
    assert isinstance(keys, list)
    return [str(key["kid"]) for key in keys if isinstance(key, dict) and "kid" in key]


def _token_signed_by_the_test(key_id: str) -> str:
    now = int(time.time())
    claims = {"iss": ENTRA_ISSUER, "aud": AUDIENCE, "iat": now, "exp": now + LIFETIME_SECONDS, "oid": "anna"}
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": key_id})


def test_the_login_endpoints_are_read_from_the_discovery_document_of_entra() -> None:
    login = oidc_adapters(_source(ENTRA_ISSUER))
    assert login is not None

    endpoints = login[1].endpoints()

    assert endpoints.authorization_url.startswith(ENTRA_ADDRESS)
    assert endpoints.token_url.startswith(ENTRA_ADDRESS)


def test_a_token_with_a_key_of_entra_but_signed_by_the_test_is_not_authenticated() -> None:
    login = oidc_adapters(_source(ENTRA_ISSUER))
    assert login is not None
    published = _published_key_ids()

    with pytest.raises(NotAuthenticatedError):
        login[0].verify(_token_signed_by_the_test(published[0]))


def test_a_token_with_a_key_entra_never_published_is_not_authenticated() -> None:
    login = oidc_adapters(_source(ENTRA_ISSUER))
    assert login is not None

    with pytest.raises(NotAuthenticatedError):
        login[0].verify(_token_signed_by_the_test(UNPUBLISHED_KEY_ID))


def test_an_issuer_entra_does_not_know_is_an_identity_provider_not_available() -> None:
    login = oidc_adapters(_source(UNKNOWN_ISSUER))
    assert login is not None

    with pytest.raises(IdentityProviderUnavailableError):
        login[1].endpoints()
    with pytest.raises(IdentityProviderUnavailableError):
        login[0].verify(_token_signed_by_the_test(UNPUBLISHED_KEY_ID))
