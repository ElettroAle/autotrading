"""Past markets of daily candles an automatic universe is chosen on."""

from datetime import datetime, timedelta
from decimal import Decimal

from autotrading.domain.flows.trial_history import CandleSpan, TrialAssetHistory, TrialHistory
from tests.fakes.trial_market_history import RULES, FakeTrialMarketHistoryAdapter
from tests.support.trial_values import SINCE


def a_daily_history(raised_from: datetime | None = None) -> TrialHistory:
    """A month before the trials and two weeks of them: BTC trades the most, ETH from the instant given, if any."""
    market = FakeTrialMarketHistoryAdapter(prices={"BTC": Decimal(60000), "ETH": Decimal(3000)})
    if raised_from is not None:
        market.volumes["ETH"] = (raised_from, Decimal(1_000_000))
    since, until = SINCE - timedelta(days=30), SINCE + timedelta(days=14)
    return TrialHistory(
        {
            asset: TrialAssetHistory(asset, RULES, daily=market.candles(asset, CandleSpan.DAY, since, until))
            for asset in ("BTC", "ETH")
        }
    )
