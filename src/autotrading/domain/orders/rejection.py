from dataclasses import dataclass
from enum import StrEnum


class RejectionReason(StrEnum):
    BELOW_MINIMUM = "importo sotto il minimo"
    INSUFFICIENT_MARGIN = "margine insufficiente"
    UNKNOWN_ASSET = "asset non disponibile"
    PRICE_BEYOND_SLIPPAGE = "prezzo oltre lo scostamento massimo"
    WOULD_CROSS_BOOK = "prezzo che incrocerebbe il libro ordini"
    OTHER = "rifiuto dell'exchange"


# A market order is an IOC limit at the slipped price: when no resting order is within it, nothing matches. An order
# that only adds liquidity is refused when its price would match at once: the book moved since it was read (R1.5.6).
_REASONS = (
    ("minimum value", RejectionReason.BELOW_MINIMUM),
    ("insufficient margin", RejectionReason.INSUFFICIENT_MARGIN),
    ("unknown asset", RejectionReason.UNKNOWN_ASSET),
    ("could not immediately match", RejectionReason.PRICE_BEYOND_SLIPPAGE),
    ("would have immediately matched", RejectionReason.WOULD_CROSS_BOOK),
)


@dataclass(frozen=True, slots=True)
class Rejection:
    """A refusal of the exchange: a reason the user reads and the original message, always kept (R0.3.3)."""

    reason: RejectionReason
    exchange_message: str

    @classmethod
    def of(cls, exchange_message: str) -> Rejection:
        text = exchange_message.lower()
        reason = next((reason for fragment, reason in _REASONS if fragment in text), RejectionReason.OTHER)
        return cls(reason, exchange_message)

    @property
    def crossed_book(self) -> bool:
        """The exchange refused an order at limit because its price would have crossed the book (R1.5.6)."""
        return self.reason is RejectionReason.WOULD_CROSS_BOOK
