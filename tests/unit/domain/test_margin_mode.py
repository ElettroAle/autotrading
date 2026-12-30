import pytest

from autotrading.domain.margin_mode import MarginMode


@pytest.mark.parametrize("chosen", [MarginMode.ISOLATED, MarginMode.CROSS])
def test_an_asset_that_admits_both_takes_the_margin_chosen_for_the_account(chosen: MarginMode) -> None:
    assert chosen.on_asset(isolated_only=False) is chosen


@pytest.mark.parametrize("chosen", [MarginMode.ISOLATED, MarginMode.CROSS])
def test_an_asset_admitted_only_isolated_stays_isolated(chosen: MarginMode) -> None:
    assert chosen.on_asset(isolated_only=True) is MarginMode.ISOLATED
