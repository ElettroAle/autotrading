import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from uuid import UUID

from autotrading.application.orders.align_quota_protections import (
    AlignQuotaProtectionsCommand,
    AlignQuotaProtectionsUseCase,
)
from autotrading.application.orders.cancel_protections import CancelProtectionsCommand, CancelProtectionsUseCase
from autotrading.application.orders.errors import NoOpenPositionError
from autotrading.application.orders.open_trading_access import OpenTradingAccessCommand, OpenTradingAccessUseCase
from autotrading.application.orders.ports import (
    ExchangeConnection,
    OrderExchangePort,
    OrderRepositoryPort,
    SendingRetryPort,
)
from autotrading.application.orders.sending import RetriedCalls, send_order, supported_exchange
from autotrading.application.orders.shared_assets import SharedAssets
from autotrading.domain.errors import AutotradingError
from autotrading.domain.orders.closing_share import ClosingShare
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.order import Order, OrderRequest, OrderSource
from autotrading.domain.orders.order_outcome import OrderOutcome
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.trading_access import TradingAccess

operations = logging.getLogger("autotrading.orders")


@dataclass(frozen=True, slots=True)
class CloseExchangePositionCommand:
    account_id: UUID
    coin: str
    # Who asks and why: a user with a manual command, for the flow whose position it closes if any, or the procedure of
    # verification it launched.
    source: OrderSource
    # The part of the position to close: the whole of it unless a manual command asks for less (R5.4.1).
    share: ClosingShare = field(default_factory=ClosingShare)


@dataclass(frozen=True, slots=True)
class ExchangeClosing:
    """The closing order as recorded, and whether it takes the whole position (R5.4.1, ADR
    chiusura-parziale-in-percentuale).
    """

    order: Order
    whole_position: bool

    @property
    def outcome(self) -> OrderOutcome:
        return OrderOutcome.of(self.order, whole_position=self.whole_position)


class CloseExchangePositionUseCase:
    """Closes in the worker the position on an asset, at a manual command of a user or for the procedure of
    verification (R0.3.2, R0.4.1, ADR 0023, ADR 0024).

    Without a position on the asset nothing is sent; otherwise the reduce-only order is sent once and recorded with
    the source of the command. An executed closing of the whole position leaves no protection of a flow behind on the
    exchange (R3.1.2). A closing of a part takes that share of the position, rounded to the step of the exchange: the
    whole position when the rest would be worth less than the exchange minimum, nothing when the part is worth less
    than it; the protections stay on what is left. The answer says whether the closing takes the whole position (R5.4.1,
    ADR chiusura-parziale-in-percentuale).

    A closing for a flow on a shared asset takes the quota of the flow alone, and leaves the protections of the other
    flows (R1.1.10, ADR aperture-e-chiusure-di-un-flusso-sulla-sua-quota).
    """

    def __init__(  # noqa: PLR0913, PLR0917 - the exchanges, the record of the orders, protections and quotas
        self,
        access: OpenTradingAccessUseCase,
        exchanges: Mapping[str, ExchangeConnection],
        orders: OrderRepositoryPort,
        slippage: Slippage,
        protections: CancelProtectionsUseCase,
        shared: SharedAssets,
        align: AlignQuotaProtectionsUseCase,
        retry: SendingRetryPort,
    ) -> None:
        self._access = access
        self._exchanges = exchanges
        self._orders = orders
        self._slippage = slippage
        self._protections = protections
        self._shared = shared
        self._align = align
        self._retry = retry

    def execute(self, command: CloseExchangePositionCommand) -> ExchangeClosing:
        with self._shared.held(command.account_id, command.coin):
            return self._closed(command)

    def _closed(self, command: CloseExchangePositionCommand) -> ExchangeClosing:
        access = self._access.execute(OpenTradingAccessCommand(command.account_id))
        exchange = supported_exchange(self._exchanges, access.exchange)
        position = self._open_position(exchange.account, access, command)
        market = exchange.market.order_market(command.coin)
        size = position.closing_size(command.share.fraction, market)
        closing = position.closing_order(self._slippage, size)
        request = OrderRequest(command.account_id, command.source, position.leverage, closing)
        order = send_order(exchange.account, access, request, market)
        self._orders.add(order)
        whole_position = size == position.size
        if order.execution is not None and whole_position:
            of_flow = command.source.flow_id if position.quota else None
            self._protections.execute(CancelProtectionsCommand(command.account_id, command.coin), of_flow)
        if order.execution is not None:
            self._aligned(command, access)
        return ExchangeClosing(order, whole_position)

    def _aligned(self, command: CloseExchangePositionCommand, access: TradingAccess) -> None:
        """The protections of a shared asset follow the quota just closed. The closing is done: a failure here is not
        its outcome, and the check of the quotas sets them at its next turn (R1.1.10).
        """
        aligning = AlignQuotaProtectionsCommand(access, command.account_id, command.coin, RetriedCalls(self._retry))
        try:
            self._align.execute(aligning)
        except AutotradingError as error:
            operations.warning(
                "protezioni delle quote lasciate al controllo successivo",
                extra={"coin": command.coin, "error": str(error)},
            )

    def _open_position(
        self, exchange: OrderExchangePort, access: TradingAccess, command: CloseExchangePositionCommand
    ) -> HeldPosition:
        holder = (command.account_id, command.source.flow_id)
        position = self._shared.position(exchange, access, holder, command.coin)
        if position is None:
            raise NoOpenPositionError(command.coin)
        return position
