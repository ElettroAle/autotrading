"""The automatic universe at a day of the past, chosen with the daily candles closed by then (R7.2.4, R4.2.2)."""

from datetime import UTC, date, datetime, time

from autotrading.domain.flows.asset_universe import AssetHistory, AssetUniverse, DailyVolume, utc_day
from autotrading.domain.flows.trial_history import CandleSpan, TrialAssetHistory, TrialHistory


def universe_at(universe: AssetUniverse, history: TrialHistory, at: datetime) -> tuple[str, ...]:
    today = utc_day(at)
    known = (_known(asset, today) for asset in history.assets.values())
    return tuple(entry.asset for entry in universe.chosen((each for each in known if each is not None), today))


def _known(asset: TrialAssetHistory, today: date) -> AssetHistory | None:
    closed = asset.closed(CandleSpan.DAY, datetime.combine(today, time(), UTC))
    if not closed:
        return None
    days = tuple(DailyVolume(utc_day(each.opened_at), each.close, each.volume) for each in closed)
    return AssetHistory(asset.asset, days, days[0].day)
