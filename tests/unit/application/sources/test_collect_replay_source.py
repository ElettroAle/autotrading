"""An active source of a trial at an instant of the past: what the real cycle recorded, otherwise the history of the
adapter, otherwise absent (R4.2.1, R4.2.2).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from autotrading.application.sources.collect_replay_source import CollectReplaySourceUseCase, ReplaySources
from autotrading.application.sources.errors import SourceHistoryUnavailableError
from autotrading.application.sources.read_indicators import ReadIndicatorsUseCase
from autotrading.domain.sources.errors import SourceNotAvailableError
from autotrading.domain.sources.indicators import INDICATORS
from autotrading.domain.sources.news import NEWS
from autotrading.domain.sources.source_catalog import OfferedSource, SourceCatalog
from autotrading.domain.sources.source_parameter import SourceParameterValue
from autotrading.domain.sources.source_sample import CycleReference, SourceSample
from tests.fakes.market_data import INDICATORS_DECLARATION, FakeMarketDataAdapter
from tests.fakes.parallel_reads import FakeParallelReadsAdapter
from tests.fakes.source_readers import InMemorySampleRepositoryAdapter
from tests.fakes.sources import FakeNewsAdapter

PLANNED = datetime(2026, 10, 1, 10, 0, tzinfo=UTC)
CATALOG = SourceCatalog(
    (OfferedSource(INDICATORS, (INDICATORS_DECLARATION,)), OfferedSource(NEWS, (FakeNewsAdapter().declaration(),)))
)
FLOW = uuid4()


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


def a_collection(
    market: FakeMarketDataAdapter, recorded: InMemorySampleRepositoryAdapter | None = None
) -> CollectReplaySourceUseCase:
    reader = ReadIndicatorsUseCase(market, FakeParallelReadsAdapter(), 60)
    sources = ReplaySources(
        FLOW, recorded or InMemorySampleRepositoryAdapter(), {("indicatori", "Hyperliquid"): reader}
    )
    return CollectReplaySourceUseCase(CATALOG, sources)


def recorded(source: str, adapter: str, asset: str | None, at: datetime = PLANNED) -> SourceSample:
    return SourceSample(CycleReference(FLOW, at), source, adapter, asset, at, at, {"valore": "registrato"})


def test_every_asset_has_its_indicators_at_the_instant_of_the_cycle() -> None:
    ask = Ask(("BTC", "ETH"))

    collected = a_collection(FakeMarketDataAdapter()).execute(ask)

    assert (collected.source, collected.adapter, collected.weight) == ("indicatori", "Hyperliquid", 7)
    assert [sample.asset for sample in collected.samples] == ["BTC", "ETH"]
    assert {(sample.cycle.flow_id, sample.cycle.planned_at, sample.collected_at) for sample in collected.samples} == {
        (ask.flow_id, PLANNED, PLANNED)
    }
    assert "prezzo" in collected.samples[0].values
    # The past keeps no open interest.
    assert "open_interest" not in collected.samples[0].values


def test_the_values_a_real_cycle_recorded_come_before_the_history_asset_by_asset() -> None:
    samples = InMemorySampleRepositoryAdapter()
    samples.add((recorded("indicatori", "Hyperliquid", "BTC"), recorded("notizie", "RSS", None)))
    ask = Ask(("BTC", "ETH"))

    collected = a_collection(FakeMarketDataAdapter(), samples).execute(ask)

    btc, eth = collected.samples
    assert (btc.values, btc.cycle.flow_id) == ({"valore": "registrato"}, ask.flow_id)
    assert (eth.asset, "prezzo" in eth.values) == ("ETH", True)


def test_a_source_without_history_has_what_was_recorded() -> None:
    samples = InMemorySampleRepositoryAdapter()
    samples.add((recorded("notizie", "RSS", None),))

    collected = a_collection(FakeMarketDataAdapter(), samples).execute(Ask(("BTC",), source="notizie", adapter="RSS"))

    assert [sample.values for sample in collected.samples] == [{"valore": "registrato"}]


def test_a_source_without_history_and_nothing_recorded_for_the_instant_is_absent_with_the_reason() -> None:
    samples = InMemorySampleRepositoryAdapter()
    samples.add((recorded("notizie", "RSS", None, PLANNED - timedelta(hours=1)),))
    collection = a_collection(FakeMarketDataAdapter(), samples)

    with pytest.raises(SourceHistoryUnavailableError, match=r"^storico non disponibile$"):
        collection.execute(Ask(("BTC",), source="notizie", adapter="RSS"))


def test_an_asset_without_data_at_that_instant_leaves_the_others_theirs() -> None:
    market = FakeMarketDataAdapter(unlisted={"SOL"})

    collected = a_collection(market).execute(Ask(("SOL", "BTC")))

    assert [sample.asset for sample in collected.samples] == ["BTC"]


def test_a_source_outside_the_catalog_is_refused() -> None:
    with pytest.raises(SourceNotAvailableError):
        a_collection(FakeMarketDataAdapter()).execute(Ask(("BTC",), source="inesistente"))
