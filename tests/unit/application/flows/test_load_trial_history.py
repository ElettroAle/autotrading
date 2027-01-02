"""The past market of a trial: which candles and funding rates are downloaded (R4.2.2, ADR
candele-orarie-e-funding-scaricati-una-volta-per-la-prova)."""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

from autotrading.application.flows.errors import TrialHistoryUnavailableError
from autotrading.application.flows.load_trial_history import (
    DAILY_WARMUP,
    HOURLY_WARMUP,
    LoadTrialHistoryCommand,
    LoadTrialHistoryUseCase,
)
from autotrading.domain.flows.asset_universe import AssetUniverse
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.trial import TrialPeriod, trial_schedule
from tests.fakes.trial_market_history import FakeTrialMarketHistoryAdapter
from tests.support.trial_values import SINCE, UNTIL, a_classic_configuration


def a_command(configuration: FlowConfiguration, until_days: int = 2) -> LoadTrialHistoryCommand:
    period = TrialPeriod(SINCE, SINCE + timedelta(days=until_days))
    return LoadTrialHistoryCommand(configuration, period, trial_schedule(configuration, period))


def test_the_assets_of_the_flow_and_the_benchmark_are_downloaded_with_their_warm_up() -> None:
    market = FakeTrialMarketHistoryAdapter(rates={"ETH": Decimal("0.0001")})

    history = LoadTrialHistoryUseCase(market).execute(a_command(a_classic_configuration(assets=("ETH",))))

    assert set(history.assets) == {"BTC", "ETH"}
    eth = history.assets["ETH"]
    assert (eth.hourly[0].opened_at, eth.daily[0].opened_at) == (SINCE - HOURLY_WARMUP, SINCE - DAILY_WARMUP)
    assert (eth.funding[0].paid_at, eth.funding[-1].paid_at) == (SINCE, UNTIL)


def test_without_the_benchmark_quoted_only_the_assets_of_the_flow_are_downloaded() -> None:
    market = FakeTrialMarketHistoryAdapter(prices={"ETH": Decimal(3000)})

    history = LoadTrialHistoryUseCase(market).execute(a_command(a_classic_configuration(assets=("ETH",))))

    assert set(history.assets) == {"ETH"}


def test_an_asset_not_quoted_is_named() -> None:
    use_case = LoadTrialHistoryUseCase(FakeTrialMarketHistoryAdapter())

    with pytest.raises(TrialHistoryUnavailableError, match="asset non quotato: SOL"):
        use_case.execute(a_command(a_classic_configuration(assets=("BTC", "SOL"))))


def test_a_period_without_candles_is_unavailable() -> None:
    market = FakeTrialMarketHistoryAdapter(listed={"BTC": UNTIL, "ETH": UNTIL})

    with pytest.raises(TrialHistoryUnavailableError, match="nessuna candela"):
        LoadTrialHistoryUseCase(market).execute(a_command(a_classic_configuration()))


def test_an_automatic_universe_downloads_the_hours_of_every_asset_it_may_choose_and_the_days_of_all() -> None:
    market = FakeTrialMarketHistoryAdapter(
        prices={"BTC": Decimal(60000), "ETH": Decimal(3000), "SOL": Decimal(1)},
        volumes={"ETH": (SINCE + timedelta(days=1), Decimal(1_000_000))},
    )
    universe = AssetUniverse(size=1, volume_days=7, minimum_age_days=0)
    configuration = replace(a_classic_configuration(assets=()), asset_universe=universe)

    history = LoadTrialHistoryUseCase(market).execute(a_command(configuration, until_days=14))

    assert set(history.assets) == {"BTC", "ETH", "SOL"}
    assert all(each.daily for each in history.assets.values())
    assert {asset for asset, each in history.assets.items() if each.hourly} == {"BTC", "ETH"}
    assert market.asked.count(("SOL", "1h")) == 0
