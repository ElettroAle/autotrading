"""The past of the market of the trials against the answers of the public info endpoint of Hyperliquid, recorded live on
2 January 2027 through the official SDK, without credentials (R4.2.2, ADR
candele-orarie-e-funding-scaricati-una-volta-per-la-prova, ADR fonti-provate-su-risposte-registrate).

- Every answer: POST https://api.hyperliquid.xyz/info, the body of the request in its recording
- meta_mainnet, all_mids_mainnet: the markets quoted, whose rules the trial applies
- trial_candles_btc_1h_mainnet, trial_candles_btc_1d_mainnet, trial_funding_btc_mainnet: 1 and 2 December 2026
- 429: the rate limit, https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/rate-limits-and-user-limits
"""

from datetime import UTC, datetime, timedelta

import pytest
from hyperliquid.utils.constants import MAINNET_API_URL

from autotrading.adapters.outbound.hyperliquid.trial_history import HyperliquidTrialMarketHistoryAdapter
from autotrading.application.flows.errors import TrialHistoryUnavailableError
from autotrading.domain.flows.trial_history import CandleSpan
from tests.support.recorded_answers import RecordedInfoSdk, RecordedService

pytestmark = pytest.mark.integration

SINCE = datetime(2026, 12, 1, tzinfo=UTC)
UNTIL = datetime(2026, 12, 3, tzinfo=UTC)
ANSWERS = (
    "meta_mainnet",
    "all_mids_mainnet",
    "trial_candles_btc_1h_mainnet",
    "trial_candles_btc_1d_mainnet",
    "trial_funding_btc_mainnet",
)


def history(service: RecordedService, pauses: list[float]) -> HyperliquidTrialMarketHistoryAdapter:
    return HyperliquidTrialMarketHistoryAdapter(RecordedInfoSdk(service), MAINNET_API_URL, pause=pauses.append)


def test_candles_funding_and_rules_are_read_from_the_answers_of_the_exchange() -> None:
    pauses: list[float] = []
    market = history(RecordedService("hyperliquid", *ANSWERS), pauses)

    assert market.rules()["BTC"].min_order_value > 0
    hourly = market.candles("BTC", CandleSpan.HOUR, SINCE, UNTIL)
    assert [each.opened_at for each in hourly] == [SINCE + timedelta(hours=hour) for hour in range(48)]
    assert all(each.low <= min(each.open, each.close) <= each.high for each in hourly)
    daily = market.candles("BTC", CandleSpan.DAY, SINCE - timedelta(days=5), UNTIL)
    assert [each.opened_at for each in daily] == [SINCE + timedelta(days=day) for day in range(-5, 2)]
    assert len(market.funding("BTC", SINCE, UNTIL)) == 48
    assert pauses == [6.0, 0.2, 2.1, 2.1, 2.3]


def test_a_refusal_for_the_limit_is_the_error_of_the_history_without_asking_again() -> None:
    pauses: list[float] = []
    service = RecordedService("hyperliquid", error="rate_limited_429")

    with pytest.raises(TrialHistoryUnavailableError, match="troppe richieste"):
        history(service, pauses).rules()
    assert (len(service.received), pauses) == (1, [])
