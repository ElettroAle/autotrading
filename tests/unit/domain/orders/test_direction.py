from autotrading.domain.orders.direction import Direction


def test_a_reversal_turns_a_position_to_the_opposite_side() -> None:
    assert Direction.LONG.opposite is Direction.SHORT
    assert Direction.SHORT.opposite is Direction.LONG
