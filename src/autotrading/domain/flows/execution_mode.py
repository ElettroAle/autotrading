from enum import StrEnum

from autotrading.domain.flows.cycle_interval import CycleInterval
from autotrading.domain.flows.errors import (
    LimitWaitAboveCycleIntervalError,
    LimitWaitBelowMinimumError,
    LimitWaitRequiredError,
    LimitWaitWithoutLimitExecutionError,
)

DEFAULT_LIMIT_WAIT_MINUTES = 240
SHORTEST_LIMIT_WAIT_MINUTES = 1


class ExecutionMode(StrEnum):
    """How the openings and closings the agent decides go to the exchange (R1.5.6).

    At market unless the user chooses otherwise. At limit the order waits at its price for the wait of the flow, whole
    minutes that never exceed the cycle interval: the next cycle would decide on a position still to form (ADR
    esecuzione-a-limite-nella-configurazione-del-flusso).
    """

    MARKET = "market"
    LIMIT = "limit"

    @property
    def label(self) -> str:
        return _LABELS[self]

    def wait_minutes(self, given: int | None, cycle_interval: CycleInterval) -> int | None:
        """The wait a configuration with this execution takes: none at market, and at limit the one given or four hours,
        the cycle interval when shorter.
        """
        if self is ExecutionMode.MARKET:
            return None
        if given is None:
            return default_limit_wait_minutes(cycle_interval)
        return given

    def check_wait(self, minutes: int | None, cycle_interval: CycleInterval) -> None:
        """Refuses a wait this execution cannot have with that cycle interval."""
        if self is ExecutionMode.MARKET:
            _require_no_wait(minutes)
            return
        if minutes is None:
            raise LimitWaitRequiredError
        if minutes < SHORTEST_LIMIT_WAIT_MINUTES:
            raise LimitWaitBelowMinimumError
        if minutes > cycle_interval.minutes:
            raise LimitWaitAboveCycleIntervalError(cycle_interval.minutes)


def default_limit_wait_minutes(cycle_interval: CycleInterval) -> int:
    """The wait a flow with that cycle interval takes at limit when none is given: four hours, the interval when
    shorter.
    """
    return min(DEFAULT_LIMIT_WAIT_MINUTES, cycle_interval.minutes)


def _require_no_wait(minutes: int | None) -> None:
    if minutes is not None:
        raise LimitWaitWithoutLimitExecutionError


_LABELS = {ExecutionMode.MARKET: "a mercato", ExecutionMode.LIMIT: "a limite"}
