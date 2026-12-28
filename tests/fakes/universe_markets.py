"""Fake of the public market data the automatic universe is chosen on (R7.2.4)."""

from datetime import date, timedelta
from decimal import Decimal

from autotrading.application.flows.errors import UniverseVolumesUnavailableError
from autotrading.domain.flows.asset_universe import AssetHistory, DailyVolume


class FakeUniverseMarketsAdapter:
    """The assets the exchange trades, each with the same volume on every closed day and the age the test gives it."""

    def __init__(self) -> None:
        # By asset: the value traded on each closed day and the days it has been quoted for.
        self.assets: dict[str, tuple[Decimal, int]] = {}
        # Assets with volumes the account cannot trade: as the real adapter, which reads only the assets traded now,
        # it leaves them out.
        self.untradable: set[str] = set()
        self.unavailable = False
        self.asked: list[tuple[int, date]] = []

    def trade(self, asset: str, daily_value: Decimal, age_days: int = 1000) -> None:
        self.assets[asset] = (daily_value, age_days)

    def remove(self, asset: str) -> None:
        self.assets.pop(asset, None)

    def histories(self, days: int, today: date) -> tuple[AssetHistory, ...]:
        self.asked.append((days, today))
        if self.unavailable:
            raise UniverseVolumesUnavailableError
        return tuple(
            self._history(asset, value, age, days, today)
            for asset, (value, age) in self.assets.items()
            if asset not in self.untradable
        )

    @staticmethod
    def _history(asset: str, value: Decimal, age: int, days: int, today: date) -> AssetHistory:
        quoted = min(age, days)
        closed = tuple(DailyVolume(today - timedelta(days=back), Decimal(1), value) for back in range(1, quoted + 1))
        return AssetHistory(asset, closed, today - timedelta(days=quoted))
