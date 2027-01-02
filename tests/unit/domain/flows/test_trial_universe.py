"""The automatic universe at a day of the past, with the daily candles closed by then (R7.2.4, R4.2.2)."""

from datetime import timedelta

from autotrading.domain.flows.asset_universe import AssetUniverse
from autotrading.domain.flows.trial_history import TrialAssetHistory, TrialHistory
from autotrading.domain.flows.trial_universe import universe_at
from tests.fakes.trial_market_history import RULES
from tests.support.trial_values import HOUR, SINCE
from tests.support.universe_histories import a_daily_history

ONE_ASSET = AssetUniverse(size=1, volume_days=7, minimum_age_days=0)
RAISED = SINCE + timedelta(days=1)


def test_the_volumes_of_the_days_still_open_are_not_seen() -> None:
    history = a_daily_history(raised_from=RAISED)

    assert universe_at(ONE_ASSET, history, RAISED + 23 * HOUR) == ("BTC",)
    assert universe_at(ONE_ASSET, history, RAISED + timedelta(days=1)) == ("ETH",)


def test_an_asset_without_a_closed_day_is_not_a_candidate() -> None:
    known = a_daily_history()
    history = TrialHistory({**known.assets, "SOL": TrialAssetHistory("SOL", RULES)})
    everyone = AssetUniverse(size=3, volume_days=7, minimum_age_days=0)

    assert universe_at(everyone, history, SINCE) == ("BTC", "ETH")


def test_the_age_counts_from_the_first_candle_known() -> None:
    old_enough = AssetUniverse(size=2, volume_days=7, minimum_age_days=30)

    assert universe_at(old_enough, a_daily_history(), SINCE - timedelta(days=1)) == ()
    assert universe_at(old_enough, a_daily_history(), SINCE) == ("BTC", "ETH")
