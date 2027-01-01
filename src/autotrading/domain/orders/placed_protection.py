from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.protection_kind import ProtectionKind


@dataclass(frozen=True, slots=True)
class PlacedProtection:
    """A protection the platform placed for a flow on an asset of its account, as it records it (R3.1.2).

    The account and the asset find it again at every closing of the position; the flow and the client order id tie
    its execution to the flow (ADR chiusure-per-protezione-nello-storico).
    """

    account_id: UUID
    flow_id: UUID
    asset: str
    kind: ProtectionKind
    trigger_price: Decimal
    # None when nothing waits on the exchange: the level of a quota of a shared asset the platform watches itself
    # (R1.1.10, ADR stop-delle-quote-sull-exchange-e-sorvegliati).
    exchange_order_id: str | None
    client_order_id: ClientOrderId
    # The quantity the order on the exchange takes; None for the whole position.
    size: Decimal | None = None
