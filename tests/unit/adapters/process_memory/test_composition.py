"""The cache of the readings of an account, composed once for the API process (ADR
cache-delle-letture-del-conto-come-decorator-in-memoria), and the one of the current values of the market, composed
once for the worker process (ADR valori-correnti-del-mercato-letti-una-volta-per-raccolta), with the candles of the
market (ADR candele-di-mercato-condivise-fra-i-cicli-concorrenti)."""

from datetime import UTC, datetime
from uuid import uuid4

from autotrading.adapters.outbound.process_memory.account_activity import ProcessMemoryAccountActivityAdapter
from autotrading.adapters.outbound.process_memory.composition import (
    process_memory_adapters,
    process_memory_market_data_adapters,
)
from autotrading.adapters.outbound.process_memory.configuration import _ProcessMemorySettings
from autotrading.adapters.outbound.process_memory.market_data import ProcessMemoryMarketDataAdapter
from autotrading.domain.sources.timeframe import Timeframe
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.account_activity import FakeAccountActivityAdapter
from tests.fakes.market_data import FakeMarketDataAdapter


def test_a_reading_of_the_account_stays_valid_ten_seconds_by_default() -> None:
    assert _ProcessMemorySettings().account_activity_validity_seconds == 10.0


def test_the_composition_decorates_the_port_for_the_tenant_of_the_request() -> None:
    remember = process_memory_adapters()

    decorated = remember(FakeAccountActivityAdapter(), TenantId.new())

    assert isinstance(decorated, ProcessMemoryAccountActivityAdapter)


def test_the_requests_of_one_composition_share_one_store() -> None:
    remember, worker = process_memory_adapters(), FakeAccountActivityAdapter()
    tenant_id, account_id = TenantId.new(), uuid4()

    remember(worker, tenant_id).execute(account_id)
    remember(worker, tenant_id).execute(account_id)

    assert worker.read == [account_id]


def test_every_composition_has_its_own_store() -> None:
    worker, tenant_id, account_id = FakeAccountActivityAdapter(), TenantId.new(), uuid4()

    process_memory_adapters()(worker, tenant_id).execute(account_id)
    process_memory_adapters()(worker, tenant_id).execute(account_id)

    assert worker.read == [account_id, account_id]


def test_the_current_values_of_the_market_stay_valid_thirty_seconds_by_default() -> None:
    assert _ProcessMemorySettings().market_snapshots_validity_seconds == 30.0


def test_the_composition_decorates_the_market_data_with_a_store_of_its_own() -> None:
    exchange = FakeMarketDataAdapter()

    market = process_memory_market_data_adapters(exchange)
    market.snapshot("BTC")
    market.snapshot("ETH")

    assert isinstance(market, ProcessMemoryMarketDataAdapter)
    assert exchange.snapshot_requests == 1


def test_the_market_data_of_the_composition_are_read_again_after_the_validity_of_the_settings() -> None:
    exchange, seconds = FakeMarketDataAdapter(), [1000.0]
    market = process_memory_market_data_adapters(exchange, lambda: seconds[0])
    market.snapshot("BTC")

    seconds[0] += _ProcessMemorySettings().market_snapshots_validity_seconds - 0.001
    market.snapshot("BTC")
    still_valid = exchange.snapshot_requests
    seconds[0] += 0.001
    market.snapshot("BTC")

    assert (still_valid, exchange.snapshot_requests) == (1, 2)


def test_every_composition_of_the_market_data_has_its_own_store() -> None:
    exchange = FakeMarketDataAdapter()

    process_memory_market_data_adapters(exchange).snapshot("BTC")
    process_memory_market_data_adapters(exchange).snapshot("BTC")

    assert exchange.snapshot_requests == 2


def test_the_market_data_of_one_composition_share_the_candles() -> None:
    exchange, now = FakeMarketDataAdapter(), datetime(2026, 12, 12, 11, 49, tzinfo=UTC)
    market = process_memory_market_data_adapters(exchange)

    market.candles("BTC", Timeframe(15), 3, now)
    market.candles("BTC", Timeframe(15), 3, now)

    assert exchange.requests == [("BTC", "15m", 3)]


def test_every_composition_of_the_market_data_has_its_own_candles() -> None:
    exchange, now = FakeMarketDataAdapter(), datetime(2026, 12, 12, 11, 49, tzinfo=UTC)

    process_memory_market_data_adapters(exchange).candles("BTC", Timeframe(15), 3, now)
    process_memory_market_data_adapters(exchange).candles("BTC", Timeframe(15), 3, now)

    assert exchange.requests == [("BTC", "15m", 3)] * 2
