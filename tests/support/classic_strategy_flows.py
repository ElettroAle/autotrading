"""Flows that decide with a classic strategy, run as the worker composes their cycles (R7.1.1, R7.2.5)."""

import re
from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal

from autotrading.application.flows.ports import AdapterRequest
from autotrading.application.flows.select_strategy_sources import SelectStrategySourcesUseCase
from autotrading.application.sources.list_sources import ListSourcesUseCase
from autotrading.domain.accounts.position import PositionSide
from autotrading.domain.flows.classic_strategy_setup import ClassicStrategySetup
from autotrading.domain.flows.cycle_step import CycleStep
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.risk_limits import RiskLimits
from autotrading.domain.flows.selections import AdapterSelection, SourceSelection
from autotrading.domain.flows.strategy_kind import StrategyKind
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.protection_order import ProtectionOrder
from autotrading.domain.sources.market_snapshot import MarketSnapshot
from tests.support.activity import a_position, an_activity
from tests.support.flow_cycle_steps import position
from tests.support.flow_cycles import ACCOUNT, FlowCycles

RELATIVE_STRENGTH = "forza_relativa"
HOURLY = "1h"
DAILY = "1d"
# Every price of the market is 100 hours ago, so the change of an asset is its current price less 100.
REFERENCE_PRICE = Decimal(100)
CANDLES = 400
# Fewer hourly candles than the period of the change: the indicators have no change for the asset.
TOO_FEW_CANDLES = 10
MAX_LEVERAGE = 5
MARGIN_LIMIT_PERCENT = Decimal(10)
FEE = Decimal("0.01")
# The flow of the background of R7.2.5, with the values of the strategy its step names.
RELATIVE_STRENGTH_FLOW = (
    r'^che "(?P<user>[^"]+)" ha il flusso "(?P<flow>[^"]+)" con la strategia "Forza relativa", capitale '
    r"(?P<capital>\d+), (?P<strong>\d+) forti, (?P<weak>\d+) deboli, quota (?P<quota>\d+)%, "
    r"leva (?P<leverage>\d+), stop loss (?P<stop>\d+)%, senza take profit$"
)
SIDES = {"long": TradeSide.LONG, "short": TradeSide.SHORT}
CHANGE = re.compile(r'"(?P<asset>[^"]+)" (?P<change>[+-]?\d+)%')


def background_parameters(strong: str, weak: str, quota: str, leverage: str, stop: str) -> dict[str, str | None]:
    """The parameters of the relative strength the background of the scenarios gives, without a take profit."""
    return {"forti": strong, "deboli": weak, "quota": quota, "leva": leverage, "stop_loss": stop, "take_profit": None}


def quoted_names(text: str) -> tuple[str, ...]:
    return tuple(re.findall(r'"([^"]+)"', text))


POSITION_SIDES = {TradeSide.LONG: PositionSide.LONG, TradeSide.SHORT: PositionSide.SHORT}


class ClassicStrategyFlows:
    """The flows of a user with a classic strategy, the changes of the market they read and the positions they hold."""

    def __init__(self, flow_cycles: FlowCycles) -> None:
        self.flow_cycles = flow_cycles
        self.held: dict[str, dict[str, TradeSide]] = {}

    def add(
        self,
        user: str,
        name: str,
        assets: tuple[str, ...],
        parameters: dict[str, str | None],
        account: str = ACCOUNT,
        *,
        strategy: str = RELATIVE_STRENGTH,
    ) -> None:
        self.flow_cycles.add_flow(user, name, assets=assets, account=account)
        for asset in assets:
            self.list_asset(asset)
        setup = ClassicStrategySetup.of(strategy, parameters, None)
        self.flow_cycles.reconfigure(name, lambda configuration: self._classic(configuration, setup, assets))

    def change(self, name: str, **parameters: str | None) -> None:
        """New values of the parameters of the strategy of the flow, over those in force."""
        current = self.flow_cycles.flow(name).configuration.assigned_classic_strategy
        assert current is not None
        texts = {key: None if value is None else str(value) for key, value in current.values.items()}
        setup = ClassicStrategySetup.of(current.strategy_key, {**texts, **parameters}, current.preset)
        self.flow_cycles.reconfigure(
            name, lambda configuration: self._classic(configuration, setup, configuration.assets)
        )

    def set_capital(self, name: str, capital: Decimal) -> None:
        self.flow_cycles.reconfigure(name, lambda configuration: replace(configuration, allocated_capital=capital))

    def list_asset(self, asset: str) -> None:
        """An asset the exchange lists at the reference price, with its orders executed at that price."""
        cycles = self.flow_cycles
        cycles.platform.order_exchange.markets[asset] = Market(
            asset, max_leverage=MAX_LEVERAGE * 4, size_decimals=3, mid_price=REFERENCE_PRICE, min_order_value=Decimal(1)
        )
        cycles.limits.set(asset, market_price=REFERENCE_PRICE)
        cycles.platform.order_exchange.fill_at = (REFERENCE_PRICE, FEE)
        self.set_change(asset, Decimal(0))

    def set_change(self, asset: str, percent: Decimal | None) -> None:
        """The change of the asset over the hours of the strategy; None leaves it without one."""
        market = self.flow_cycles.market
        if percent is None:
            market.closes[asset, HOURLY] = [REFERENCE_PRICE] * TOO_FEW_CANDLES
            return
        market.closes[asset, HOURLY] = [REFERENCE_PRICE] * CANDLES
        price = REFERENCE_PRICE + percent
        market.current[asset] = MarketSnapshot(price, price, Decimal(1000), Decimal("0.0001"))

    def set_volatility(self, asset: str, percent: Decimal | None) -> None:
        """The daily changes of the asset, up and down by the percent in turn; None leaves it without daily candles."""
        market = self.flow_cycles.market
        if percent is None:
            market.closes[asset, DAILY] = [REFERENCE_PRICE] * TOO_FEW_CANDLES
            return
        high = REFERENCE_PRICE * (1 + percent / 100)
        market.closes[asset, DAILY] = [REFERENCE_PRICE if day % 2 else high for day in range(CANDLES)]

    def hold(self, name: str, asset: str, side: TradeSide) -> None:
        """A position of the flow as the exchange and the account show it."""
        cycles = self.flow_cycles
        self.held.setdefault(name, {})[asset] = side
        size = Decimal(1)
        cycles.platform.hyperliquid.open_position(
            cycles.credentials_of(name), position(asset, POSITION_SIDES[side], size=size)
        )
        address = cycles.credentials_of(name).value("account_address")
        direction = Direction.LONG if side is TradeSide.LONG else Direction.SHORT
        cycles.platform.order_exchange.positions[address, asset] = HeldPosition(
            asset, direction, size, 2, REFERENCE_PRICE
        )
        shown = tuple(
            replace(a_position(held, margin=Decimal(50), size=size, leverage=2), side=held_side)
            for held, held_side in self.held[name].items()
        )
        cycles.platform.activity_reader.activities[address] = an_activity(positions=shown)
        signed = size if side is TradeSide.LONG else -size
        cycles.platform.ledger.expect(cycles.flow(name).id, asset, signed)

    def run(self, name: str) -> None:
        self.flow_cycles.run(name)

    def decision(self, name: str) -> dict[str, object]:
        document = self.flow_cycles.last_record(name).document(CycleStep.AGENT_DECISION)
        assert document is not None
        decision = document["decisione_della_strategia"]
        assert isinstance(decision, dict)
        return decision

    def asset_decision(self, name: str, asset: str) -> dict[str, object]:
        assets = self.decision(name)["asset"]
        assert isinstance(assets, list)
        [chosen] = [each for each in assets if each["asset"] == asset]
        assert isinstance(chosen, dict)
        return chosen

    def risk_outcome(self, name: str, asset: str) -> dict[str, object]:
        document = self.flow_cycles.last_record(name).document(CycleStep.RISK_CHECK)
        assert document is not None
        outcomes = document["esiti"]
        assert isinstance(outcomes, list)
        [outcome] = [each for each in outcomes if each["asset"] == asset]
        assert isinstance(outcome, dict)
        return outcome

    def opened(self, side: str | None = None) -> list[str]:
        """The assets the cycle opened, on the side asked or on either."""
        sent = [order for order in self.flow_cycles.platform.order_exchange.sent if not order.reduce_only]
        return [order.coin for order in sent if side is None or order.direction is Direction(side)]

    def protections(self, name: str, asset: str) -> tuple[ProtectionOrder, ...]:
        address = self.flow_cycles.credentials_of(name).value("account_address")
        return self.flow_cycles.platform.protection_exchange.of(address, asset)

    def closed(self) -> list[str]:
        return [order.coin for order in self.flow_cycles.platform.order_exchange.sent if order.reduce_only]

    def _classic(
        self, configuration: FlowConfiguration, setup: ClassicStrategySetup, assets: tuple[str, ...]
    ) -> FlowConfiguration:
        return replace(
            configuration,
            assets=assets,
            strategy_kind=StrategyKind.CLASSIC,
            classic_strategy=setup,
            model=None,
            sources=self._sources_of(setup),
            risk_limits=RiskLimits(MAX_LEVERAGE, MARGIN_LIMIT_PERCENT),
        )

    def _sources_of(self, setup: ClassicStrategySetup) -> tuple[SourceSelection, ...]:
        """The sources the strategy activates, as the selection of the flows derives them, each read by the market."""
        catalog = ListSourcesUseCase(self.flow_cycles.systems())
        return SelectStrategySourcesUseCase(catalog, _CatalogSettings(catalog)).execute(setup.sources)


class _CatalogSettings:
    """The parameters of the adapters resolved by the catalog, at the weight the flows of the cycles have."""

    def __init__(self, catalog: ListSourcesUseCase) -> None:
        self._catalog = catalog

    def execute(self, source: str, adapters: Sequence[AdapterRequest]) -> SourceSelection:
        offered = self._catalog.execute().find(source)
        return SourceSelection(
            source,
            tuple(AdapterSelection(each.name, 5, offered.settings(each.name, each.parameters)) for each in adapters),
        )
