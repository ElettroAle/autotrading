"""Classic flows created and changed through the use cases of the API, as the dashboard and the tools ask (R7.1.1)."""

from dataclasses import replace
from decimal import Decimal

from autotrading.application.flows.create_flow import CreateFlowCommand, StrategyRequest
from autotrading.application.flows.modify_flow import ModifyFlowCommand
from autotrading.domain.flows.flow import Flow
from tests.support.flow_steps import valid_command
from tests.support.flows import account_id_of, scenario_catalog
from tests.support.platform import HYPERLIQUID, Platform

CLASSIC = "classica"
RELATIVE_STRENGTH = "forza_relativa"
STRATEGY_NAMES = {"Forza relativa": RELATIVE_STRENGTH}
PRESET = "14 giorni, 34 asset, 5 contro 5"
ASSETS = ("BTC", "ETH")
SIX_ASSETS = ("BTC", "ETH", "SOL", "XRP", "DOGE", "ADA")


def classic_platform() -> Platform:
    """The platform with the models of the scenarios and six assets the exchange trades, enough for a ranking."""
    platform = Platform()
    platform.model_catalog = scenario_catalog()
    platform.markets[HYPERLIQUID].assets = frozenset(SIX_ASSETS)
    return platform


def classic_command(
    platform: Platform,
    user: str,
    name: str,
    parameters: dict[str, str | None],
    *,
    account: str = "test-1",
    assets: tuple[str, ...] = ASSETS,
    preset: str | None = None,
) -> CreateFlowCommand:
    """A complete flow with the relative strength and no model: what it decides with is its strategy."""
    return replace(
        valid_command(platform, user, name),
        account_id=account_id_of(platform, user, account),
        assets=assets,
        model=None,
        allocated_capital=Decimal(500),
        strategy=StrategyRequest(CLASSIC, RELATIVE_STRENGTH, parameters, preset),
    )


def create_classic(
    platform: Platform,
    user: str,
    name: str,
    parameters: dict[str, str | None],
    *,
    assets: tuple[str, ...] = ASSETS,
    preset: str | None = None,
) -> Flow:
    command = classic_command(platform, user, name, parameters, assets=assets, preset=preset)
    return platform.use_cases_of(user).create_flow.execute(command)


def change_strategy(platform: Platform, user: str, flow: Flow, parameters: dict[str, str | None]) -> Flow:
    """New values of the parameters of the strategy in force: the others keep theirs (R1.1.3)."""
    command = ModifyFlowCommand(flow.id, strategy=StrategyRequest(CLASSIC, parameters=parameters))
    return platform.use_cases_of(user).modify_flow.execute(command)


def flow_named(platform: Platform, user: str, name: str) -> Flow:
    [flow] = [flow for flow in platform.use_cases_of(user).list_flows.execute() if flow.name.value == name]
    return flow
