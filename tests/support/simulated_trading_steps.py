"""What the worker features of the simulated exchange share (R6.3.2, R6.3.3, R6.3.4, R6.3.5): the orders of a flow sent
as the cycle sends them, the settlement of a round, and the real price, which is the market of the fake order exchange
as Hyperliquid mainnet is for the installation.
"""

from dataclasses import replace
from decimal import Decimal

from pytest_bdd import given, when

from autotrading.application.orders.cancel_protections import CancelProtectionsUseCase
from autotrading.application.orders.execute_flow_orders import ExecuteFlowOrdersUseCase, FlowOrderProtection
from autotrading.application.orders.open_trading_access import OpenTradingAccessUseCase
from autotrading.application.orders.protect_flow_position import ProtectFlowPositionUseCase
from autotrading.application.orders.settle_simulated_positions import (
    SettleSimulatedPositionsCommand,
    SettleSimulatedPositionsUseCase,
)
from autotrading.application.orders.update_flow_protection import UpdateFlowProtectionUseCase
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.account_repository import InMemoryAccountRepositoryAdapter
from tests.fakes.pause import FakePauseAdapter
from tests.fakes.protection_repository import InMemoryProtectionRepositoryAdapter
from tests.fakes.simulated_exchange import SIMULATED
from tests.support.platform import Platform
from tests.support.retries import unlimited_retry
from tests.support.shared_assets import alignment
from tests.support.steps import quoted

# What Hyperliquid takes of the value of an order at the market price, as the reading of the real market declares it.
TAKER_FEE_RATE = Decimal("0.00045")


def charge_taker_fee(platform: Platform) -> None:
    for coin, market in platform.order_exchange.markets.items():
        platform.order_exchange.markets[coin] = replace(market, taker_fee_rate=TAKER_FEE_RATE)


def flow_orders(platform: Platform, tenant_id: TenantId) -> ExecuteFlowOrdersUseCase:
    """What the worker composes to send the orders of a cycle (bootstrap.cycle_of), on the fake adapters."""
    access = OpenTradingAccessUseCase(
        InMemoryAccountRepositoryAdapter(platform.accounts, tenant_id), platform.credential_opener()
    )
    connections = platform.order_connections(tenant_id)
    protections = InMemoryProtectionRepositoryAdapter(platform.protections, tenant_id)
    orders = platform.orders_of(tenant_id)
    shared = platform.shared_assets(tenant_id)
    align = alignment(connections, protections, shared)
    protection = FlowOrderProtection(
        ProtectFlowPositionUseCase(connections, protections, orders, platform.slippage, shared, align),
        CancelProtectionsUseCase(access, connections, protections),
        UpdateFlowProtectionUseCase(connections, protections, shared, align),
        align,
    )
    return ExecuteFlowOrdersUseCase(
        access,
        connections,
        orders,
        platform.slippage,
        protection,
        unlimited_retry(FakePauseAdapter()),
        platform.place_waiting_orders(tenant_id, connections),
        shared,
    )


def settles(platform: Platform) -> None:
    """A round of the worker, at the instant of the simulated exchange: the simulated orders at limit of every tenant
    on the real trades, the funding of its positions on the real rates, then its positions on the real prices of now.
    """
    SettleSimulatedPositionsUseCase(
        platform.order_exchange,
        platform.real_trades,
        platform.funding_rates,
        platform.tenants,
        lambda tenant_id: platform.simulated_exchanges(tenant_id)[SIMULATED],
    ).execute(SettleSimulatedPositionsCommand(platform.offers_simulated_exchange().now))


def real_price(platform: Platform, price: Decimal) -> None:
    markets = platform.order_exchange.markets
    markets["BTC"] = replace(markets["BTC"], mid_price=price)


@given(quoted("che il prezzo reale di BTC è {price} USDC"))
def real_price_is(platform: Platform, price: str) -> None:
    real_price(platform, Decimal(price))


@when(quoted("il prezzo reale di BTC scende a {price} USDC"))
def price_falls_to(platform: Platform, price: str) -> None:
    real_price(platform, Decimal(price))
    settles(platform)
