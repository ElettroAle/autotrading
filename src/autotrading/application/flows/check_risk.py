from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from autotrading.application.flows.errors import FlowExchangeUnavailableError
from autotrading.application.flows.ports import ExchangeLimitsPort
from autotrading.domain.flows.risk_check import RiskCheck, RiskPolicy, RiskState
from autotrading.domain.flows.risk_outcome import BlockedDecision, DeferredOpening, RiskOutcome
from autotrading.domain.flows.trade_intent import CloseIntent, HoldIntent, OpenIntent, TradeIntent


@dataclass(frozen=True, slots=True)
class CheckRiskCommand:
    """The decisions of a cycle, with the risk policy, the state of the flow read at the start of the cycle and the
    exchange of its account.
    """

    intents: tuple[TradeIntent, ...]
    policy: RiskPolicy
    state: RiskState
    exchange: str


@dataclass(frozen=True, slots=True)
class CheckedDecisions:
    """The outcome of every decision, in their order, and the liquidity of the flow each opening checked was checked
    with, by asset: what the record of the cycle tells of the openings checked after the closes (ADR
    aperture-controllate-dopo-le-chiusure-del-ciclo).
    """

    outcomes: tuple[RiskOutcome, ...]
    liquidity: Mapping[str, Decimal]


class CheckRiskUseCase:
    """Turns each decision of the agent into an approved order, a blocked decision or a hold (R1.5.1-R1.5.4).

    A blocked decision never stops the others of the cycle; an approved opening commits its margin, so the next
    decisions see only the liquidity left (ADR 0065). In a cycle with an approved close the openings wait for the
    closes (ADR aperture-controllate-dopo-le-chiusure-del-ciclo).
    """

    def __init__(self, exchange_limits: Mapping[str, ExchangeLimitsPort]) -> None:
        self._exchange_limits = exchange_limits

    def execute(self, command: CheckRiskCommand) -> CheckedDecisions:
        exchange_limits = self._exchange_limits.get(command.exchange)
        if exchange_limits is None:
            raise FlowExchangeUnavailableError
        check = RiskCheck(command.policy, command.state, command.intents)
        checked = tuple(_checked(check, exchange_limits, intent) for intent in command.intents)
        return CheckedDecisions(
            tuple(outcome for outcome, _ in checked),
            {outcome.asset: available for outcome, available in checked if available is not None},
        )


def _checked(
    check: RiskCheck, exchange_limits: ExchangeLimitsPort, intent: TradeIntent
) -> tuple[RiskOutcome, Decimal | None]:
    """The outcome of the decision, with the liquidity it met if it is an opening checked now."""
    available = check.available_liquidity
    outcome = _outcome(check, exchange_limits, intent)
    if not isinstance(intent, OpenIntent) or isinstance(outcome, DeferredOpening):
        return outcome, None
    return outcome, available


def _outcome(check: RiskCheck, exchange_limits: ExchangeLimitsPort, intent: TradeIntent) -> RiskOutcome:
    """An opening, an update and a close of a part of a position read the limits of the exchange; an update without a
    position is blocked by the check before its limits matter (R3.1.3), an opening waiting for the closes before they
    are read. A close of the whole position reads none (R5.4.1).
    """
    if isinstance(intent, HoldIntent) or (isinstance(intent, CloseIntent) and not intent.is_partial):
        return check.outcome(intent, None)
    if isinstance(intent, OpenIntent) and check.opens_after_closes:
        return check.outcome(intent, None)
    limits = exchange_limits.limits(intent.asset)
    if limits is None and isinstance(intent, OpenIntent):
        return BlockedDecision.untradable(intent.asset)
    return check.outcome(intent, limits)
