"""The margin mode of a position, shared by the account that chooses it, the orders that open with it and the simulated
exchange that liquidates by it (ADR margine-isolato-o-in-comune-scelto-per-conto).
"""

from __future__ import annotations

from enum import StrEnum


class MarginMode(StrEnum):
    """How the exchange guarantees a position: with its own margin, or with the balance of the whole account.

    Isolated is what an account has until its user chooses otherwise: several flows may share it, and an isolated
    position loses at most its own margin and is liquidated alone (RF-03.03).
    """

    ISOLATED = "isolated"
    CROSS = "cross"

    def on_asset(self, *, isolated_only: bool) -> MarginMode:
        """The margin a position opens with on an asset, from the one chosen for the account: an asset the exchange
        admits only isolated stays isolated.
        """
        return MarginMode.ISOLATED if isolated_only else self
