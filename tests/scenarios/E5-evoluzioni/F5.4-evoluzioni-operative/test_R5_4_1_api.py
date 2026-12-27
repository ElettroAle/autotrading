"""The partial close a user commands by hand, through the API (R5.4.1).

ADR-chiusura-parziale-in-percentuale: the manual close accepts the percentage of the position, whatever the option of
the flow; the worker, reached in process, sends the reduce-only order for that part of it. A flow created without the
option has it off.
"""

from dataclasses import dataclass, field, replace
from decimal import Decimal

import httpx2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.adapters.inbound.api.app import HealthReport, create_api
from autotrading.application.tenancy.resolve_tenant import ResolveTenantUseCase
from autotrading.domain.accounts.credentials import Credentials
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.trading_access import TradingAccess
from tests.support.flows import OPENROUTER_MODEL, a_configuration, a_flow, scenario_catalog
from tests.support.identity_provider import IdentityProvider
from tests.support.platform import HYPERLIQUID, Platform, registration
from tests.support.steps import quoted

scenarios("E5-evoluzioni/F5.4-evoluzioni-operative/R5.4.1-chiusura-parziale/api/R5.4.1-chiusura-parziale.feature")

USER = "anna"
ACCOUNT = "principale"
LEVERAGE = 10
NEW_ASSET = "ETH"
PROVIDER_KEY = "K-OPENROUTER-TEST"
OPTION_STATES = {"attiva": True, "spenta": False}


def number(text: str) -> Decimal:
    return Decimal(text.replace(",", "."))


@dataclass
class Session:
    """The platform behind its API, as the owner of the flow reaches it with a token of the identity provider."""

    platform: Platform = field(default_factory=Platform)
    identity_provider: IdentityProvider = field(default_factory=IdentityProvider)
    credentials: Credentials | None = None
    response: httpx2.Response | None = None
    created: dict[str, object] | None = None

    def api(self) -> FastAPI:
        provider = self.identity_provider
        health = HealthReport(version="1.0.0", environment="dev")
        resolve_tenant = ResolveTenantUseCase(self.platform.tenants)
        return create_api(health, resolve_tenant, self.platform.for_tenant, provider.authentication())

    def post_as(self, user: str, path: str, body: object) -> None:
        self.response = TestClient(self.api()).post(path, json=body, headers=self.token_of(user))

    def get_as(self, user: str, path: str) -> dict[str, object]:
        response = TestClient(self.api()).get(path, headers=self.token_of(user))
        assert response.status_code == 200, response.text
        body = response.json()
        assert isinstance(body, dict)
        return body

    def token_of(self, user: str) -> dict[str, str]:
        token = self.identity_provider.token_for(self.platform.directory.person(user))
        return {"Authorization": f"Bearer {token}"}

    def access(self) -> TradingAccess:
        assert self.credentials is not None
        return TradingAccess(HYPERLIQUID, self.credentials.values)

    def held(self, coin: str) -> HeldPosition | None:
        return self.platform.order_exchange.positions.get((self.access().value("account_address"), coin))


@pytest.fixture
def session() -> Session:
    return Session()


@given(quoted('che il flusso "{flow}" ha una posizione long di {size} "{asset}" aperta a {price}'))
def long_position(session: Session, flow: str, size: str, asset: str, price: str) -> None:
    platform = session.platform
    platform.directory.person(USER).roles.add("Utente")
    session.credentials = platform.accepted_credentials()
    platform.register_account(USER, registration(ACCOUNT, HYPERLIQUID, session.credentials))
    account_id = platform.account_named(USER, ACCOUNT).id.value
    configured = a_flow(
        platform.tenant_of(USER),
        name=flow,
        status=FlowStatus.ACTIVE,
        account_id=account_id,
        configuration=a_configuration(assets=(asset,)),
    )
    platform.flows.flows.append(configured)
    platform.flows.save_version(configured)
    exchange = platform.order_exchange
    exchange.markets[asset] = replace(exchange.markets[asset], mid_price=number(price))
    exchange.hold(session.access(), HeldPosition(asset, Direction.LONG, number(size), LEVERAGE, number(price)))


@given(parsers.re(r'^che "(?P<flow>[^"]+)" ha la chiusura parziale (?P<state>attiva|spenta)$'))
def partial_close_option(session: Session, flow: str, state: str) -> None:
    flows = session.platform.flows.flows
    [index] = [index for index, saved in enumerate(flows) if saved.name.value == flow]
    flows[index] = replace(
        flows[index], configuration=replace(flows[index].configuration, partial_close=OPTION_STATES[state])
    )


@when(quoted('"{user}" crea il flusso "{flow}" senza indicare la chiusura parziale'))
def user_creates_flow(session: Session, user: str, flow: str) -> None:
    session.platform.model_catalog = scenario_catalog()
    session.post_as(user, "/provider-keys", {"provider": "openrouter", "key": {"api_key": PROVIDER_KEY}})
    exchange_assets = session.platform.markets[HYPERLIQUID]
    exchange_assets.assets = exchange_assets.assets | {NEW_ASSET}
    request = {
        "name": flow,
        "account_id": str(session.platform.account_named(user, ACCOUNT).id.value),
        "assets": [NEW_ASSET],
        "model": OPENROUTER_MODEL,
        "max_leverage": 5,
        "max_margin_exposure_percent": "10",
        "allocated_capital": "100",
    }
    session.post_as(user, "/flows", request)
    assert session.response is not None
    assert session.response.status_code == 201, session.response.text
    session.created = session.response.json()


@when(quoted('"{user}" chiude manualmente il {percent}% della posizione su "{coin}"'))
def user_closes_part(session: Session, user: str, percent: str, coin: str) -> None:
    account_id = session.platform.account_named(user, ACCOUNT).id.value
    session.post_as(user, f"/accounts/{account_id}/positions/{coin}/close", {"percent": int(percent)})


@then(quoted('resta aperta una posizione di {size} "{coin}"'))
def rest_open(session: Session, size: str, coin: str) -> None:
    assert session.response is not None
    assert session.response.status_code == 200, session.response.text
    [closing] = session.platform.order_exchange.sent
    assert (closing.coin, closing.reduce_only) == (coin, True)
    held = session.held(coin)
    assert held is not None
    assert (held.direction, held.size) == (Direction.LONG, number(size))


@then(parsers.re(r'^"(?P<flow>[^"]+)" ha la chiusura parziale (?P<state>attiva|spenta)$'))
def option_of_flow(session: Session, flow: str, state: str) -> None:
    assert session.created is not None
    assert session.created["name"] == flow
    read = session.get_as(USER, f"/flows/{session.created['id']}")
    assert (session.created["partial_close"], read["partial_close"]) == (OPTION_STATES[state], OPTION_STATES[state])
