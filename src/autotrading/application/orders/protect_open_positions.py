from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from autotrading.application.orders.align_quota_protections import (
    AlignQuotaProtectionsCommand,
    AlignQuotaProtectionsUseCase,
    LevelChange,
)
from autotrading.application.orders.open_trading_access import OpenTradingAccessCommand, OpenTradingAccessUseCase
from autotrading.application.orders.ports import ExchangeConnection, ProtectionRepositoryPort, SendingRetryPort
from autotrading.application.orders.sending import (
    ProtectionPlacing,
    RetriedCalls,
    held_protections,
    supported_exchange,
)
from autotrading.application.orders.shared_assets import SharedAssets
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.failed_order_attempt import FailedOrderAttempt
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.placed_protection import PlacedProtection
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_note import ProtectionNote
from autotrading.domain.orders.protection_order import ProtectionOrder
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.rejection import Rejection
from autotrading.domain.orders.trading_access import TradingAccess


@dataclass(frozen=True, slots=True)
class ProtectOpenPositionsCommand:
    """The flow at the start of the execution of the orders of its cycle: its account, assets and default stop loss."""

    account_id: UUID
    flow_id: UUID
    assets: tuple[str, ...]
    default_stop_loss_percent: Decimal


@dataclass(frozen=True, slots=True)
class _Account:
    access: TradingAccess
    exchange: ExchangeConnection
    calls: RetriedCalls


class ProtectOpenPositionsUseCase:
    """At every cycle, a position of the flow without a stop loss waiting on the exchange gets the default stop loss of
    the flow on its entry price: the positions opened before the flow had it included (R3.1.2).

    A stop loss the exchange refuses is recorded and tried again at the next cycle. A temporary error is retried in the
    cycle, and a stop loss tried again is never placed twice (ADR protezioni-ritentate-nel-ciclo): what the use case
    returns is what the cycle records, the notes of the refusals and the attempts that failed.

    On a shared asset the position of the flow is its quota, whose default stop loss is set with the protections of the
    other quotas (R1.1.10, ADR stop-delle-quote-sull-exchange-e-sorvegliati).
    """

    def __init__(  # noqa: PLR0913, PLR0917 - the account, its exchange, the protections and quotas, and the retry
        self,
        access: OpenTradingAccessUseCase,
        exchanges: Mapping[str, ExchangeConnection],
        protections: ProtectionRepositoryPort,
        retry: SendingRetryPort,
        shared: SharedAssets,
        align: AlignQuotaProtectionsUseCase,
    ) -> None:
        self._access = access
        self._exchanges = exchanges
        self._protections = protections
        self._retry = retry
        self._shared = shared
        self._align = align

    def execute(self, command: ProtectOpenPositionsCommand) -> tuple[ProtectionNote | FailedOrderAttempt, ...]:
        calls = RetriedCalls(self._retry)
        access = calls.run(None, lambda: self._access.execute(OpenTradingAccessCommand(command.account_id)))
        account = _Account(access, supported_exchange(self._exchanges, access.exchange), calls)
        refusals = (self._protected_asset(account, command, asset) for asset in command.assets)
        notes = tuple(note for note in refusals if note is not None)
        return (*notes, *calls.failed)

    def _protected_asset(
        self, account: _Account, command: ProtectOpenPositionsCommand, asset: str
    ) -> ProtectionNote | None:
        quotas = account.calls.run(asset, lambda: self._shared.quotas(command.account_id, asset))
        if quotas is not None:
            return self._protected_quota(account, command, asset)
        position = self._unprotected(account, asset)
        return None if position is None else self._protected(account, command, position)

    def _protected_quota(
        self, account: _Account, command: ProtectOpenPositionsCommand, asset: str
    ) -> ProtectionNote | None:
        with self._shared.held(command.account_id, asset):
            holder = (command.account_id, command.flow_id)
            position = account.calls.run(
                asset, lambda: self._shared.position(account.exchange.account, account.access, holder, asset)
            )
            if position is None or self._has_stop(command, asset):
                return None
            stop = self._default_stop(command, position.direction, position.entry_price)
            if stop is None:
                return None
            change = LevelChange(command.flow_id, ProtectionKind.STOP_LOSS, stop)
            aligning = AlignQuotaProtectionsCommand(account.access, command.account_id, asset, account.calls, (change,))
            refusals = self._align.execute(aligning) or ()
        refused = next((each for each in refusals if each.flow_id == command.flow_id), None)
        return None if refused is None else _not_placed(asset, refused.message)

    def _has_stop(self, command: ProtectOpenPositionsCommand, asset: str) -> bool:
        return any(
            (protection.flow_id, protection.kind) == (command.flow_id, ProtectionKind.STOP_LOSS)
            for protection in self._protections.placed(command.account_id, asset)
        )

    @staticmethod
    def _default_stop(
        command: ProtectOpenPositionsCommand, direction: Direction, entry_price: Decimal
    ) -> Decimal | None:
        request = ProtectionRequest(None, None, command.default_stop_loss_percent, None)
        return request.levels_at(direction, entry_price).stop

    @staticmethod
    def _unprotected(account: _Account, asset: str) -> HeldPosition | None:
        held = account.calls.run(asset, lambda: held_protections(account.exchange, account.access, asset))
        if held is None or held.has_stop_loss:
            return None
        return held.position

    def _protected(
        self, account: _Account, command: ProtectOpenPositionsCommand, position: HeldPosition
    ) -> ProtectionNote | None:
        stop = self._default_stop(command, position.direction, position.entry_price)
        if stop is None:
            return None
        market = account.calls.run(position.coin, lambda: account.exchange.market.market(position.coin))
        order = ProtectionOrder(position.coin, ProtectionKind.STOP_LOSS, position.direction, market.rounded_price(stop))
        placing = ProtectionPlacing(account.exchange.protections, account.access, order)
        order_id = account.calls.run(position.coin, placing.attempt)
        if isinstance(order_id, Rejection):
            return _not_placed(position.coin, order_id.exchange_message)
        self._protections.add(
            PlacedProtection(
                command.account_id,
                command.flow_id,
                position.coin,
                order.kind,
                order.trigger_price,
                order_id,
                order.client_order_id,
            )
        )
        return None


def _not_placed(asset: str, refusal: str) -> ProtectionNote:
    return ProtectionNote(asset, f"stop loss non piazzato su {asset}, {refusal}")
