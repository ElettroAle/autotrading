from dataclasses import dataclass, replace
from decimal import Decimal

from autotrading.domain.margin_mode import MarginMode
from autotrading.domain.orders.simulation.simulated_position import SimulatedPosition

ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class SimulatedAccount:
    """The virtual balance of an account on the simulated exchange and its open positions (R6.3.2).

    The balance is what the account holds without the unrealized PnL: the fees, the realized PnL and the movements move
    it. The value of the account adds the unrealized PnL at the last price read, as an exchange shows it; the margin of
    the open positions is part of that value and not available to new ones, and neither is the margin the orders
    waiting at limit commit (R6.3.4), which the book that holds them keeps here.

    The assets in `cross_assets` are set to margin in common (R6.3.6): their positions are guaranteed together by the
    balance, the margin of the isolated ones and the one committed apart (ADR
    liquidazione-del-margine-in-comune-sul-simulato).
    """

    balance: Decimal
    positions: tuple[SimulatedPosition, ...] = ()
    committed_margin: Decimal = ZERO
    cross_assets: frozenset[str] = frozenset()

    @property
    def unrealized_pnl(self) -> Decimal:
        return sum((position.unrealized_pnl(position.mark) for position in self.positions), ZERO)

    @property
    def value(self) -> Decimal:
        return self.balance + self.unrealized_pnl

    @property
    def available_margin(self) -> Decimal:
        return self.value - sum((position.margin for position in self.positions), ZERO) - self.committed_margin

    @property
    def common_positions(self) -> tuple[SimulatedPosition, ...]:
        return tuple(position for position in self.positions if position.in_common)

    @property
    def isolated_margin(self) -> Decimal:
        """The margin set apart for the isolated positions, which no position in common can consume."""
        return sum((position.margin for position in self.positions if not position.in_common), ZERO)

    @property
    def common_value(self) -> Decimal:
        """What guarantees the positions in common at their last prices."""
        common_pnl = sum((position.unrealized_pnl(position.mark) for position in self.common_positions), ZERO)
        return self.balance + common_pnl - self.isolated_margin - self.committed_margin

    @property
    def common_maintenance(self) -> Decimal:
        return sum((position.maintenance_margin for position in self.common_positions), ZERO)

    @property
    def common_liquidated(self) -> bool:
        return bool(self.common_positions) and self.common_value <= self.common_maintenance

    @property
    def uncovered_loss(self) -> Decimal:
        """With no position in common left, what their losses took beyond the balance that was theirs: the exchange
        takes none of it, neither below zero nor out of the margin of the isolated positions.
        """
        if self.common_positions:
            return ZERO
        return max(self.isolated_margin - self.balance, ZERO)

    def margin_mode_of(self, coin: str) -> MarginMode:
        return MarginMode.CROSS if coin in self.cross_assets else MarginMode.ISOLATED

    def with_margin_mode(self, coin: str, margin_mode: MarginMode) -> SimulatedAccount:
        others = self.cross_assets - {coin}
        return replace(self, cross_assets=others | {coin} if margin_mode is MarginMode.CROSS else others)

    def liquidation_price_of(self, position: SimulatedPosition) -> Decimal | None:
        """The price of its asset at which the position is liquidated, the other prices unchanged; none when no price
        of the asset can liquidate the positions in common.
        """
        if not position.in_common:
            return position.liquidation_price
        others_value = self.common_value - position.unrealized_pnl(position.mark)
        others_maintenance = self.common_maintenance - position.maintenance_margin
        signed_size = position.signed_size
        price = (others_maintenance - others_value + signed_size * position.entry_price) / (
            signed_size - position.maintenance_rate * position.size
        )
        return price if price > 0 else None

    def position_of(self, coin: str) -> SimulatedPosition | None:
        return next((position for position in self.positions if position.coin == coin), None)

    def with_position(self, coin: str, position: SimulatedPosition | None) -> SimulatedAccount:
        """The account with the position of the coin replaced, or gone when there is none."""
        others = tuple(held for held in self.positions if held.coin != coin)
        return replace(self, positions=others if position is None else (*others, position))

    def moved(self, amount: Decimal) -> SimulatedAccount:
        return replace(self, balance=self.balance + amount)
