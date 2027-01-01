"""The total of an account as the API and the MCP server answer it (R2.2.9, ADR
vista-complessiva-del-conto-come-lettura-dalle-letture-registrate)."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from autotrading.adapters.inbound.api.account_total import AccountTotalResponse
from autotrading.adapters.inbound.api.app import HealthReport, create_api
from autotrading.adapters.inbound.mcp.account_total_views import AccountTotalView
from autotrading.application.tenancy.resolve_tenant import ResolveTenantUseCase
from autotrading.domain.flows.account_total import (
    AccountTotal,
    AssetTotal,
    FlowHeldPosition,
    FlowLine,
    ValuePoint,
)
from autotrading.domain.flows.trade_side import TradeSide
from tests.support.flows import scenario_catalog
from tests.support.identity_provider import IdentityProvider
from tests.support.lifecycle_steps import Lifecycle, add_flow
from tests.support.platform import Platform

FLOW = uuid4()
AT = datetime(2026, 12, 20, 12, tzinfo=UTC)


def a_total(
    percent: str | None = "4.00", stop: str | None = "90.00", side: TradeSide | None = TradeSide.LONG
) -> AccountTotal:
    held = FlowHeldPosition(
        FLOW,
        "alfa",
        TradeSide.LONG,
        Decimal("1.50"),
        Decimal(100),
        None if stop is None else Decimal(stop),
        Decimal(-2),
    )
    shown = None if percent is None else Decimal(percent)
    line = FlowLine(FLOW, "alfa", Decimal("1040.00"), Decimal(40), shown, (ValuePoint(AT, Decimal(1040)),))
    asset = AssetTotal("SOL", side, Decimal("1.5"), Decimal("1.5"), Decimal(0), Decimal(-2), (held,))
    return AccountTotal(
        "USDC", Decimal("1040.00"), Decimal(40), shown, (ValuePoint(AT, Decimal(1040)),), (line,), (asset,)
    )


def test_amounts_travel_as_texts_without_trailing_zeros() -> None:
    answered = AccountTotalResponse.of(a_total()).model_dump(mode="json")

    assert answered == {
        "currency": "USDC",
        "value": "1040",
        "gain": "40",
        "gain_percent": "4.00",
        "points": [{"instant": "2026-12-20T12:00:00Z", "value": "1040"}],
        "flows": [
            {
                "flow_id": str(FLOW),
                "flow_name": "alfa",
                "value": "1040",
                "gain": "40",
                "weight_percent": "4.00",
                "points": [{"instant": "2026-12-20T12:00:00Z", "value": "1040"}],
            }
        ],
        "assets": [
            {
                "asset": "SOL",
                "side": "long",
                "size": "1.5",
                "long_size": "1.5",
                "short_size": "0",
                "unrealized_pnl": "-2",
                "quotas": [
                    {
                        "flow_id": str(FLOW),
                        "flow_name": "alfa",
                        "side": "long",
                        "size": "1.5",
                        "entry_price": "100",
                        "stop_price": "90",
                        "unrealized_pnl": "-2",
                    }
                ],
            }
        ],
    }


def test_missing_percents_stop_and_side_are_null() -> None:
    answered = AccountTotalResponse.of(a_total(percent=None, stop=None, side=None))
    shown = AccountTotalView.of(a_total(percent=None, stop=None, side=None))

    assert (answered.gain_percent, answered.flows[0].weight_percent, answered.assets[0].side) == (None, None, None)
    assert (shown.gain_percent, shown.flows[0].weight_percent, shown.assets[0].side) == (None, None, None)
    assert (answered.assets[0].quotas[0].stop_price, shown.assets[0].quotas[0].stop_price) == (None, None)


def test_the_tool_answers_the_fields_and_texts_of_the_api() -> None:
    shown = AccountTotalView.of(a_total())

    assert (shown.value, shown.gain_percent, shown.points[0].instant) == ("1040", "4.00", "2026-12-20T12:00:00Z")
    assert (shown.flows[0].weight_percent, shown.assets[0].quotas[0].stop_price) == ("4.00", "90")


def client_of(platform: Platform, user: str) -> TestClient:
    provider = IdentityProvider()
    api = create_api(
        HealthReport("1.0.0", "dev"),
        ResolveTenantUseCase(platform.tenants),
        platform.for_tenant,
        provider.authentication(),
    )
    person = platform.directory.person(user)
    person.roles.add("Utente")
    return TestClient(api, headers={"Authorization": f"Bearer {provider.token_for(person)}"})


def an_account_of_anna(platform: Platform) -> UUID:
    platform.model_catalog = scenario_catalog()
    flow = add_flow(platform, Lifecycle(), "anna", "alfa", assets=("SOL",))
    return flow.assigned_account_id


def test_the_route_answers_the_total_of_the_account_in_the_period() -> None:
    platform = Platform()
    account_id = an_account_of_anna(platform)

    response = client_of(platform, "anna").get(f"/accounts/{account_id}/total", params={"period": "7d"})

    assert response.status_code == 200
    assert [line["flow_name"] for line in response.json()["flows"]] == ["alfa"]


def test_the_account_of_another_tenant_is_not_found() -> None:
    platform = Platform()
    account_id = an_account_of_anna(platform)

    assert client_of(platform, "bruno").get(f"/accounts/{account_id}/total").status_code == 404
