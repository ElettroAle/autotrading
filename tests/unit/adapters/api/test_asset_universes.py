"""R7.2.4: the automatic universe of the assets through the API, ADR universo-automatico-degli-asset-per-volume."""

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from autotrading.adapters.inbound.api.app import HealthReport, create_api
from autotrading.application.tenancy.resolve_tenant import ResolveTenantUseCase
from autotrading.domain.flows.asset_universe import UniverseUpdate
from autotrading.domain.flows.flow_id import FlowId
from tests.fakes.flow_universe_repository import InMemoryFlowUniverseRepositoryAdapter
from tests.support.flows import OPENROUTER_MODEL, account_id_of, scenario_catalog
from tests.support.identity_provider import IdentityProvider
from tests.support.platform import Platform
from tests.support.problems import reason_of

Client = Callable[[str], TestClient]
UPDATE = UniverseUpdate(datetime(2025, 12, 15, tzinfo=UTC), ("BTC", "SUI"), ("SUI",), ("ARB",))


@pytest.fixture
def platform() -> Platform:
    platform = Platform()
    platform.model_catalog = scenario_catalog()
    for asset, value in (("BTC", 900), ("ETH", 800), ("SOL", 700)):
        platform.universe_markets.trade(asset, Decimal(value))
    platform.universe_markets.trade("NUOVO", Decimal(1000), age_days=40)
    return platform


@pytest.fixture
def client_of(platform: Platform) -> Client:
    provider = IdentityProvider()
    api = create_api(
        HealthReport("1.0.0", "dev"),
        ResolveTenantUseCase(platform.tenants),
        platform.for_tenant,
        provider.authentication(),
    )

    def client(user: str) -> TestClient:
        person = platform.directory.person(user)
        person.roles.add("Utente")
        client = TestClient(api, headers={"Authorization": f"Bearer {provider.token_for(person)}"})
        client.post("/provider-keys", json={"provider": "openrouter", "key": {"api_key": "K-OPENROUTER-TEST"}})
        return client

    return client


def a_request(platform: Platform, user: str, **changes: Any) -> dict[str, Any]:
    return {
        "name": "universo",
        "account_id": str(account_id_of(platform, user)),
        "model": OPENROUTER_MODEL,
        "max_leverage": 5,
        "max_margin_exposure_percent": "10",
        "allocated_capital": "400.00",
        **changes,
    }


def test_the_list_of_today_has_place_volume_and_age_of_every_asset(client_of: Client, platform: Platform) -> None:
    anna = client_of("anna")
    account_id = account_id_of(platform, "anna")

    response = anna.get(f"/accounts/{account_id}/asset-universe", params={"size": 2, "volume_days": 7})

    assert (response.status_code, response.json()) == (
        200,
        [
            {"rank": 1, "asset": "BTC", "volume": "6300", "age_days": 366},
            {"rank": 2, "asset": "ETH", "volume": "5600", "age_days": 366},
        ],
    )


def test_a_parameter_out_of_range_is_refused_with_its_reason(client_of: Client, platform: Platform) -> None:
    anna = client_of("anna")

    response = anna.get(f"/accounts/{account_id_of(platform, 'anna')}/asset-universe", params={"size": 150})

    assert (response.status_code, reason_of(response)["detail"]) == (400, "numero di asset da 1 a 100")


def test_volumes_not_available_answer_service_unavailable(client_of: Client, platform: Platform) -> None:
    anna = client_of("anna")
    platform.universe_markets.unavailable = True

    response = anna.get(f"/accounts/{account_id_of(platform, 'anna')}/asset-universe")

    assert (response.status_code, reason_of(response)["detail"]) == (503, "volumi non disponibili")


def test_a_flow_created_with_the_universe_answers_its_parameters_and_no_assets(
    client_of: Client, platform: Platform
) -> None:
    anna = client_of("anna")

    response = anna.post("/flows", json=a_request(platform, "anna", asset_universe={"size": 20}))

    assert response.status_code == 201
    body = response.json()
    assert (body["assets"], body["asset_universe"]) == ([], {"size": 20, "volume_days": 30, "minimum_age_days": 90})
    assert "assets" not in body["missing"]


def test_the_universe_is_changed_and_turned_back_into_the_list(client_of: Client, platform: Platform) -> None:
    anna = client_of("anna")
    flow_id = anna.post("/flows", json=a_request(platform, "anna", asset_universe={"active": True})).json()["id"]

    changed = anna.patch(f"/flows/{flow_id}", json={"asset_universe": {"minimum_age_days": 30}}).json()
    kept = anna.patch(f"/flows/{flow_id}", json={"instructions": "prudente"}).json()
    listed = anna.patch(f"/flows/{flow_id}", json={"asset_universe": {"active": False}, "assets": ["BTC"]}).json()

    assert changed["asset_universe"] == {"size": 34, "volume_days": 30, "minimum_age_days": 30}
    assert kept["asset_universe"] == changed["asset_universe"]
    assert (listed["asset_universe"], listed["assets"]) == (None, ["BTC"])
    version = anna.get(f"/flows/{flow_id}/versions/2").json()
    assert version["asset_universe"] == changed["asset_universe"]


def test_the_universe_of_a_flow_answers_its_latest_update_and_the_next(client_of: Client, platform: Platform) -> None:
    anna = client_of("anna")
    flow = anna.post("/flows", json=a_request(platform, "anna", asset_universe={"active": True})).json()
    before = anna.get(f"/flows/{flow['id']}/asset-universe").json()
    [saved] = [each for each in platform.flows.flows if each.id == FlowId(UUID(flow["id"]))]
    InMemoryFlowUniverseRepositoryAdapter(platform.flows, saved.tenant_id).add(saved, UPDATE)

    response = anna.get(f"/flows/{flow['id']}/asset-universe")

    parameters = {"size": 34, "volume_days": 30, "minimum_age_days": 90}
    assert before == {
        "parameters": parameters,
        "updated_at": None,
        "next_update": None,
        "assets": [],
        "entered": [],
        "exited": [],
    }
    assert response.json() == {
        "parameters": parameters,
        "updated_at": "2025-12-15T00:00:00Z",
        "next_update": "2025-12-22T00:00:00Z",
        "assets": ["BTC", "SUI"],
        "entered": ["SUI"],
        "exited": ["ARB"],
    }


def test_a_flow_with_the_list_has_no_universe(client_of: Client, platform: Platform) -> None:
    anna = client_of("anna")
    flow = anna.post("/flows", json=a_request(platform, "anna", assets=["BTC"])).json()

    response = anna.get(f"/flows/{flow['id']}/asset-universe")

    assert (response.status_code, response.json(), flow["asset_universe"]) == (200, None, None)


def test_the_universe_of_a_flow_of_another_tenant_is_not_found(client_of: Client, platform: Platform) -> None:
    flow = client_of("anna").post("/flows", json=a_request(platform, "anna", asset_universe={"active": True})).json()

    assert client_of("bruno").get(f"/flows/{flow['id']}/asset-universe").status_code == 404
    assert client_of("bruno").get(f"/flows/{uuid4()}/asset-universe").status_code == 404
