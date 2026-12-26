from decimal import Decimal

from autotrading.domain.flows.risk_outcome import (
    ApprovedClose,
    ApprovedOpening,
    BlockedDecision,
    DeferredOpening,
    HeldPosition,
    openings_after_closes,
)
from autotrading.domain.flows.trade_intent import OpenIntent
from autotrading.domain.flows.trade_side import TradeSide


def an_opening(asset: str, side: TradeSide = TradeSide.LONG) -> OpenIntent:
    return OpenIntent(asset, side, Decimal("0.1"), 2, 70)


def test_the_openings_after_the_closes_are_those_of_reversals_and_deferred_in_the_order_of_the_decisions() -> None:
    # ADR aperture-controllate-dopo-le-chiusure-del-ciclo: one check after the closes, in the order of the agent.
    outcomes = (
        DeferredOpening("SOL", an_opening("SOL")),
        ApprovedClose("NEAR"),
        ApprovedClose("BTC", an_opening("BTC", TradeSide.SHORT)),
        DeferredOpening("ETH", an_opening("ETH")),
    )

    assert openings_after_closes(outcomes) == (
        an_opening("SOL"),
        an_opening("BTC", TradeSide.SHORT),
        an_opening("ETH"),
    )


def test_a_cycle_without_waiting_openings_has_none_after_the_closes() -> None:
    outcomes = (
        ApprovedClose("NEAR"),
        ApprovedOpening("SOL", TradeSide.LONG, Decimal(100), 2, ()),
        BlockedDecision("ETH", "nessuna posizione aperta su ETH"),
        HeldPosition("BTC"),
    )

    assert openings_after_closes(outcomes) == ()
