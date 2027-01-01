"""The default stop loss of the positions found without one (R3.1.2), here of a flow without it (R5.5.10)."""

from decimal import Decimal
from uuid import uuid4

from autotrading.application.orders.protect_open_positions import (
    ProtectOpenPositionsCommand,
    ProtectOpenPositionsUseCase,
)
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.held_position import HeldPosition
from tests.fakes.order_exchange import FakeOrderExchangeAdapter
from tests.fakes.pause import FakePauseAdapter
from tests.fakes.protection_exchange import FakeProtectionExchangeAdapter
from tests.fakes.protection_repository import InMemoryProtectionRepositoryAdapter, ProtectionStore
from tests.fakes.trading_access import TENANT, FakeTradingAccessAdapter
from tests.support.exchange_connections import connection_of
from tests.support.retries import unlimited_retry
from tests.support.shared_assets import alignment, no_shared_assets
from tests.support.trading import HYPERLIQUID, new_access


def test_without_a_default_stop_a_position_without_stop_gets_none() -> None:
    accesses, account_id = FakeTradingAccessAdapter(), uuid4()
    accesses.accesses[account_id] = new_access()
    exchange, protections = FakeOrderExchangeAdapter(), FakeProtectionExchangeAdapter()
    exchange.hold(accesses.accesses[account_id], HeldPosition("BTC", Direction.LONG, Decimal(1), 2, Decimal(100)))
    exchanges = {HYPERLIQUID: connection_of(exchange, protections)}
    recorded = InMemoryProtectionRepositoryAdapter(ProtectionStore(), TENANT)
    use_case = ProtectOpenPositionsUseCase(
        accesses.use_case,
        exchanges,
        recorded,
        unlimited_retry(FakePauseAdapter()),
        no_shared_assets(),
        alignment(exchanges, recorded),
    )

    notes = use_case.execute(ProtectOpenPositionsCommand(account_id, uuid4(), ("BTC",), Decimal(0)))

    assert (notes, protections.placed) == ((), [])
