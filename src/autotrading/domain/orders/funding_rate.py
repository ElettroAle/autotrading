from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

HOUR = timedelta(hours=1)


@dataclass(frozen=True, slots=True)
class HourlyFundingRate:
    """The funding rate the real market published for an asset at the turn of an hour, at the instant it published it:
    with a positive rate the longs pay the shorts, with a negative one the shorts pay the longs (R6.3.5, ADR
    funding-orario-del-conto-simulato-dai-tassi-reali).
    """

    paid_at: datetime
    rate: Decimal


def hour_turned(since: datetime, now: datetime) -> bool:
    """Whether an hour turned after the instant and by now: only then the real market may have published a rate."""
    turn = since.astimezone(UTC).replace(minute=0, second=0, microsecond=0) + HOUR
    return turn <= now
