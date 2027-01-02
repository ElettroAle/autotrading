"""The indicators of a trial at an instant of the past, collected without recording them (R4.2.2)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from autotrading.application.sources.collect_replay_source import CollectReplaySourceUseCase
from autotrading.domain.sources.errors import SourceNotAvailableError
from autotrading.domain.sources.indicators import INDICATORS
from autotrading.domain.sources.source_catalog import OfferedSource, SourceCatalog
from autotrading.domain.sources.source_parameter import SourceParameterValue
from tests.fakes.market_data import INDICATORS_DECLARATION, FakeMarketDataAdapter
from tests.fakes.parallel_reads import FakeParallelReadsAdapter

PLANNED = datetime(2026, 10, 1, 10, 0, tzinfo=UTC)
CATALOG = SourceCatalog((OfferedSource(INDICATORS, (INDICATORS_DECLARATION,)),))


@dataclass(frozen=True)
class Ask:
    assets: tuple[str, ...]
    source: str = "indicatori"
    flow_id: UUID = field(default_factory=uuid4)
    adapter: str = "Hyperliquid"
    weight: int = 7
    parameters: Mapping[str, SourceParameterValue] = field(default_factory=lambda: frozendict({}))
    planned_at: datetime = PLANNED
    asked_at: datetime = PLANNED
    cycle_minutes: int = 60


def a_collection(market: FakeMarketDataAdapter) -> CollectReplaySourceUseCase:
    return CollectReplaySourceUseCase(CATALOG, market, FakeParallelReadsAdapter())


def test_every_asset_has_its_indicators_at_the_instant_of_the_cycle() -> None:
    ask = Ask(("BTC", "ETH"))

    collected = a_collection(FakeMarketDataAdapter()).execute(ask)

    assert (collected.source, collected.adapter, collected.weight) == ("indicatori", "Hyperliquid", 7)
    assert [sample.asset for sample in collected.samples] == ["BTC", "ETH"]
    assert {(sample.cycle.flow_id, sample.cycle.planned_at, sample.collected_at) for sample in collected.samples} == {
        (ask.flow_id, PLANNED, PLANNED)
    }
    assert "prezzo" in collected.samples[0].values


def test_an_asset_without_data_at_that_instant_leaves_the_others_theirs() -> None:
    market = FakeMarketDataAdapter(unlisted={"SOL"})

    collected = a_collection(market).execute(Ask(("SOL", "BTC")))

    assert [sample.asset for sample in collected.samples] == ["BTC"]


def test_a_source_outside_the_catalog_is_refused() -> None:
    with pytest.raises(SourceNotAvailableError):
        a_collection(FakeMarketDataAdapter()).execute(Ask(("BTC",), source="notizie"))
