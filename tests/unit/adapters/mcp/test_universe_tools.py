"""R7.2.4: the automatic universe through the tools answers what the API answers, on the same use cases of the tenant
(ADR universo-automatico-degli-asset-per-volume)."""

from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal

import pytest

from autotrading.domain.flows.asset_universe import AssetUniverse
from tests.support.api_session import ApiSession
from tests.support.flow_cycles import FlowCycles
from tests.support.json_values import json_objects
from tests.support.mcp_session import McpSession, body_of


class Universes:
    """A flow of anna on the universe of the first two assets by volume, after its first cycle; one with the list."""

    def __init__(self) -> None:
        self.cycles = FlowCycles()
        for asset, value in (("BTC", 900), ("ETH", 800), ("SOL", 700)):
            self.cycles.universe_markets.trade(asset, Decimal(value))
        self.cycles.add_flow("anna", "beta")
        self.cycles.reconfigure("beta", lambda each: replace(each, assets=(), asset_universe=AssetUniverse(2)))
        self.cycles.add_flow("anna", "alfa", assets=("DOGE",))
        self.cycles.run("beta", "10:00")
        self.mcp = McpSession(self.cycles.platform)
        self.api = ApiSession(self.cycles.platform)
        self.beta = str(self.cycles.flow("beta").id.value)
        self.account_id = str(self.cycles.flow("beta").account_id)

    def read(self, tool: str, arguments: Mapping[str, object]) -> dict[str, object]:
        result = self.mcp.call_as("anna", tool, arguments)
        assert not result.is_error, body_of(result)
        return body_of(result)

    def shown(self, path: str) -> object:
        answer = self.api.get_as("anna", path)
        assert answer.status_code == 200, answer.text
        return answer.json()


@pytest.fixture(scope="module")
def universes() -> Universes:
    return Universes()


def test_the_universe_of_a_flow_is_the_one_of_the_api(universes: Universes) -> None:
    universe = universes.read("read_flow_universe", {"flow_id": universes.beta})

    assert universe == universes.shown(f"/flows/{universes.beta}/asset-universe")
    assert (universe["assets"], universe["entered"], universe["exited"]) == (["BTC", "ETH"], ["BTC", "ETH"], [])
    assert (universe["updated_at"], universe["next_update"]) == ("2026-11-12T10:00:00Z", "2026-11-16T00:00:00Z")


def test_a_flow_with_the_list_has_a_universe_without_parameters(universes: Universes) -> None:
    alfa = str(universes.cycles.flow("alfa").id.value)

    universe = universes.read("read_flow_universe", {"flow_id": alfa})

    assert universe == {
        "parameters": None,
        "updated_at": None,
        "next_update": None,
        "assets": [],
        "entered": [],
        "exited": [],
    }


def test_the_list_of_today_is_the_one_of_the_api(universes: Universes) -> None:
    arguments = {"account_id": universes.account_id, "parameters": {"size": 3, "volume_days": 7}}

    entries = json_objects(universes.read("preview_asset_universe", arguments)["entries"])

    assert entries == universes.shown(f"/accounts/{universes.account_id}/asset-universe?size=3&volume_days=7")
    assert [entry["asset"] for entry in entries] == ["BTC", "ETH", "SOL"]


def test_the_list_of_today_of_the_flow_being_modified_has_its_assets(universes: Universes) -> None:
    arguments = {"account_id": universes.account_id, "flow_id": universes.beta}

    entries = json_objects(universes.read("preview_asset_universe", arguments)["entries"])

    assert [entry["asset"] for entry in entries] == ["BTC", "ETH", "SOL"]


def test_a_parameter_out_of_range_is_an_error_with_its_reason(universes: Universes) -> None:
    result = universes.mcp.call_as(
        "anna", "preview_asset_universe", {"account_id": universes.account_id, "parameters": {"size": 150}}
    )

    assert result.is_error
    assert body_of(result)["detail"] == "numero di asset da 1 a 100"


def test_a_flow_is_created_and_modified_with_the_universe(universes: Universes) -> None:
    flow = universes.read(
        "create_flow",
        {
            "flow": {
                "account_id": universes.account_id,
                "name": "gamma",
                "model": universes.cycles.flow("beta").configuration.assigned_model.name,
                "allocated_capital": "50",
                "max_leverage": 3,
                "max_margin_exposure_percent": "10",
                "asset_universe": {"size": 5},
            }
        },
    )
    modified = universes.read(
        "modify_flow", {"flow_id": flow["id"], "modification": {"asset_universe": {"active": False}, "assets": ["SOL"]}}
    )

    assert flow["asset_universe"] == {"size": 5, "volume_days": 30, "minimum_age_days": 90}
    assert (modified["asset_universe"], modified["assets"]) == (None, ["SOL"])
