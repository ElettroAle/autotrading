from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class _ProcessMemorySettings:
    """How long the API keeps a reading of an account for the dashboard: the owner chose 10 seconds (Bug 635). How long
    the worker keeps the current values of the market: half a minute, so the price an agent reads beside the closed
    candles is still the one of now (ADR valori-correnti-del-mercato-letti-una-volta-per-raccolta).
    """

    account_activity_validity_seconds: float = 10.0
    market_snapshots_validity_seconds: float = 30.0
