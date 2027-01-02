"""Whether the model of a trial may already know the period it replays (R4.2.5, ADR
cutoff-dei-modelli-per-le-prove).
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum

from autotrading.domain.italian_text import date_text

UNKNOWN_CUTOFF = "cutoff del modello sconosciuto, risultato da prendere con cautela"


class CutoffOrigin(StrEnum):
    CATALOG = "catalogo"
    USER = "utente"


@dataclass(frozen=True, slots=True)
class ModelCutoff:
    """The day the training of a model stops, and who says so: the catalog wins over the user."""

    day: date
    origin: CutoffOrigin

    @classmethod
    def of(cls, catalog: date | None, declared: date | None) -> ModelCutoff | None:
        if catalog is not None:
            return cls(catalog, CutoffOrigin.CATALOG)
        if declared is not None:
            return cls(declared, CutoffOrigin.USER)
        return None


@dataclass(frozen=True, slots=True)
class CutoffNotice:
    """What the user is warned of: the trial is potentially tainted, or nobody knows whether it is; no message when
    there is nothing to warn of.
    """

    potentially_tainted: bool = False
    message: str | None = None

    @classmethod
    def over(cls, cutoff: ModelCutoff | None, since: datetime) -> CutoffNotice:
        """The notice of a period that starts at `since`; empty when it starts at the cutoff or after it."""
        if cutoff is None:
            return cls(False, UNKNOWN_CUTOFF)
        if since.astimezone(UTC).date() >= cutoff.day:
            return NO_NOTICE
        message = f"potenzialmente viziata: il periodo inizia prima del cutoff del modello, {date_text(cutoff.day)}"
        return cls(True, message)


NO_NOTICE = CutoffNotice()
