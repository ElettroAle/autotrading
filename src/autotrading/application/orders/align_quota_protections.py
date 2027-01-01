from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from autotrading.application.orders.ports import (
    ExchangeConnection,
    HeldQuotaPort,
    ProtectionRepositoryPort,
)
from autotrading.application.orders.sending import (
    ProtectionPlacing,
    RetriedCalls,
    cancel_protection,
    supported_exchange,
    waiting_order_ids,
)
from autotrading.application.orders.shared_assets import SharedAssets
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.placed_protection import PlacedProtection
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_order import ProtectionOrder, level_reached
from autotrading.domain.orders.quota_protection import ProtectedQuota, QuotaLevel, covered_sizes
from autotrading.domain.orders.rejection import Rejection
from autotrading.domain.orders.trading_access import TradingAccess

ZERO = Decimal(0)
type _Key = tuple[UUID, ProtectionKind]


@dataclass(frozen=True, slots=True)
class LevelChange:
    """A new level of the protection of a quota, or none when it is to be removed."""

    flow_id: UUID
    kind: ProtectionKind
    price: Decimal | None


@dataclass(frozen=True, slots=True)
class AlignQuotaProtectionsCommand:
    access: TradingAccess
    account_id: UUID
    asset: str
    calls: RetriedCalls
    changes: tuple[LevelChange, ...] = ()


@dataclass(frozen=True, slots=True)
class ProtectionRefusal:
    """A protection of a quota the exchange refused, with its message."""

    flow_id: UUID
    kind: ProtectionKind
    message: str


@dataclass(frozen=True, slots=True)
class _Reading:
    """The protections of a shared asset as they are now: recorded, waiting on the exchange, and what is wanted."""

    command: AlignQuotaProtectionsCommand
    exchange: ExchangeConnection
    market: Market
    net: Decimal
    quotas: Mapping[UUID, HeldQuotaPort]
    recorded: Mapping[_Key, PlacedProtection]
    waiting: frozenset[str]

    def wanted(self) -> dict[_Key, Decimal]:
        """The level of each quota: the one in force, unless the command changes it."""
        levels = {key: protection.trigger_price for key, protection in self.recorded.items()}
        for change in self.command.changes:
            key = (change.flow_id, change.kind)
            if change.price is None:
                levels.pop(key, None)
                continue
            levels[key] = self.market.rounded_price(change.price)
        return {key: price for key, price in levels.items() if key[0] in self.quotas}

    def covered(self, levels: Mapping[_Key, Decimal]) -> dict[_Key, Decimal]:
        """The quantity of each level that waits on the exchange."""
        covered: dict[_Key, Decimal] = {}
        for kind in ProtectionKind:
            protected = (
                ProtectedQuota(QuotaLevel(flow_id, kind, price), self.quotas[flow_id].size)
                for (flow_id, each), price in levels.items()
                if each is kind
            )
            covered |= {(flow_id, kind): size for flow_id, size in covered_sizes(protected, self.net).items()}
        return covered

    def in_force(self, key: _Key, level: Decimal, size: Decimal) -> bool:
        """Whether the record already holds the level with that quantity waiting on the exchange. A level the price
        reached is left as it is: the exchange is executing it, or the platform closes the quota.
        """
        recorded = self.recorded.get(key)
        if recorded is None or recorded.trigger_price != level:
            return False
        direction = Direction.of_size(self.quotas[key[0]].size)
        if level_reached(key[1], direction, level, self.market.mid_price):
            return True
        if recorded.exchange_order_id not in self.waiting:
            return size == ZERO
        return recorded.size == size


class AlignQuotaProtectionsUseCase:
    """Sets the protections on the exchange of a shared asset from the quotas of its flows and their levels: one order
    for each quota in the direction of the position of the account, for its quantity, the level closest to the price
    first, until the position is covered; the other levels are only recorded, for the platform to watch (R1.1.10, ADR
    stop-delle-quote-sull-exchange-e-sorvegliati).

    The new order is placed before the one it replaces is cancelled, and a refusal leaves the previous one in force.
    The protections of a flow without a quota left go. The caller holds the asset.
    """

    def __init__(
        self,
        exchanges: Mapping[str, ExchangeConnection],
        protections: ProtectionRepositoryPort,
        shared: SharedAssets,
    ) -> None:
        self._exchanges = exchanges
        self._protections = protections
        self._shared = shared

    def execute(self, command: AlignQuotaProtectionsCommand) -> tuple[ProtectionRefusal, ...] | None:
        """The protections refused; None, with nothing done, for an asset not shared."""
        quotas = command.calls.run(command.asset, lambda: self._shared.quotas(command.account_id, command.asset))
        if quotas is None:
            return None
        reading = self._read(command, quotas)
        levels = reading.wanted()
        covered = reading.covered(levels)
        refusals = tuple(
            self._set(reading, key, level, covered.get(key, ZERO))
            for key, level in levels.items()
            if not reading.in_force(key, level, covered.get(key, ZERO))
        )
        for key in reading.recorded.keys() - levels.keys():
            self._drop(reading, key)
        return tuple(refusal for refusal in refusals if refusal is not None)

    def _read(self, command: AlignQuotaProtectionsCommand, quotas: Sequence[HeldQuotaPort]) -> _Reading:
        exchange = supported_exchange(self._exchanges, command.access.exchange)
        asset, access, calls = command.asset, command.access, command.calls
        position = calls.run(asset, lambda: exchange.account.position(access, asset))
        waiting = calls.run(asset, lambda: waiting_order_ids(exchange.protections, access, asset))
        net = ZERO
        if position is not None:
            net = position.size if position.direction is Direction.LONG else -position.size
        return _Reading(
            command,
            exchange,
            calls.run(asset, lambda: exchange.market.market(asset)),
            net,
            {quota.flow_id: quota for quota in quotas},
            {
                (protection.flow_id, protection.kind): protection
                for protection in self._protections.placed(command.account_id, asset)
            },
            waiting,
        )

    def _set(self, reading: _Reading, key: _Key, level: Decimal, size: Decimal) -> ProtectionRefusal | None:
        command = reading.command
        flow_id, kind = key
        direction = Direction.of_size(reading.quotas[flow_id].size)
        order = ProtectionOrder(command.asset, kind, direction, level, size=size)
        order_id: str | None = None
        if size:
            placing = ProtectionPlacing(reading.exchange.protections, command.access, order)
            placed = command.calls.run(command.asset, placing.attempt)
            if isinstance(placed, Rejection):
                return ProtectionRefusal(flow_id, kind, placed.exchange_message)
            order_id = placed
        self._drop(reading, key)
        self._protections.add(
            PlacedProtection(
                command.account_id,
                flow_id,
                command.asset,
                kind,
                level,
                order_id,
                order.client_order_id,
                size if size else None,
            )
        )
        return None

    def _drop(self, reading: _Reading, key: _Key) -> None:
        recorded = reading.recorded.get(key)
        if recorded is None:
            return
        command = reading.command
        command.calls.run(
            command.asset, lambda: cancel_protection(reading.exchange.protections, command.access, recorded)
        )
        self._protections.remove(command.account_id, command.asset, recorded.kind, recorded.flow_id)
