"""R7.2.4: the automatic universe of the assets of a flow, chosen by volume among the assets quoted for long enough, and
updated in the first cycle from each Monday at 00:00 UTC (ADR universo-automatico-degli-asset-per-volume)."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from autotrading.domain.flows.asset_universe import (
    AssetHistory,
    AssetUniverse,
    DailyVolume,
    UniverseEntry,
    UniverseUpdate,
    next_universe_update,
    universe_due,
)
from autotrading.domain.flows.configuration_difference import ConfigurationDifference, differences
from autotrading.domain.flows.errors import (
    FlowAssignmentMissingError,
    UniverseMinimumAgeOutOfRangeError,
    UniverseSizeOutOfRangeError,
    UniverseVolumeDaysOutOfRangeError,
)
from autotrading.domain.flows.flow_setting import FlowSetting
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.support.flows import a_configuration, a_flow

TODAY = date(2025, 12, 22)
OLD = TODAY - timedelta(days=400)


def history(asset: str, daily_value: int, *, days: int = 30, listed_on: date = OLD, close: int = 1) -> AssetHistory:
    """An asset traded for the same value on each of the last closed days."""
    return AssetHistory(
        asset,
        tuple(
            DailyVolume(TODAY - timedelta(days=back), Decimal(close), Decimal(daily_value) / close)
            for back in range(1, days + 1)
        ),
        listed_on,
    )


def test_the_defaults_are_34_assets_over_30_days_quoted_for_90_days() -> None:
    assert AssetUniverse() == AssetUniverse(34, 30, 90)
    assert AssetUniverse.of(None, None, None) == AssetUniverse()
    assert AssetUniverse.of(10, 7, 0) == AssetUniverse(10, 7, 0)


@pytest.mark.parametrize("size", [1, 100])
def test_takes_a_number_of_assets_from_1_to_100(size: int) -> None:
    assert AssetUniverse(size=size).size == size


@pytest.mark.parametrize("size", [0, 101, 150])
def test_refuses_a_number_of_assets_out_of_1_to_100(size: int) -> None:
    with pytest.raises(UniverseSizeOutOfRangeError, match="numero di asset da 1 a 100") as refusal:
        AssetUniverse(size=size)

    assert refusal.value.setting is FlowSetting.UNIVERSE_SIZE
    assert refusal.value.status_code == 400


@pytest.mark.parametrize("days", [6, 91])
def test_refuses_days_of_volume_out_of_7_to_90(days: int) -> None:
    with pytest.raises(UniverseVolumeDaysOutOfRangeError, match="giorni di volume da 7 a 90"):
        AssetUniverse(volume_days=days)


@pytest.mark.parametrize("age", [-1, 366])
def test_refuses_a_minimum_age_out_of_0_to_365(age: int) -> None:
    with pytest.raises(UniverseMinimumAgeOutOfRangeError, match="età minima da 0 a 365 giorni"):
        AssetUniverse(minimum_age_days=age)


def test_the_volume_of_a_day_is_its_close_times_its_volume() -> None:
    assert DailyVolume(TODAY, Decimal(2), Decimal("1.5")).value == Decimal(3)


def test_chooses_the_first_assets_by_volume_with_place_volume_and_age() -> None:
    histories = [history("ETH", 200), history("BTC", 300), history("SOL", 100)]

    chosen = AssetUniverse(size=2).chosen(histories, frozenset(), TODAY)

    assert chosen == (
        UniverseEntry(1, "BTC", Decimal(9000), 400),
        UniverseEntry(2, "ETH", Decimal(6000), 400),
    )


def test_sums_only_the_closed_days_of_the_universe() -> None:
    long_history = history("BTC", 10, days=60, close=2)
    today_too = replace(long_history, days=(*long_history.days, DailyVolume(TODAY, Decimal(1), Decimal(10**6))))

    [entry] = AssetUniverse(size=1, volume_days=7).chosen([today_too], frozenset(), TODAY)

    assert entry.volume == Decimal(70)


def test_equal_volumes_go_in_alphabetical_order() -> None:
    chosen = AssetUniverse(size=2).chosen([history("SOL", 5), history("ARB", 5), history("ETH", 5)], frozenset(), TODAY)

    assert [entry.asset for entry in chosen] == ["ARB", "ETH"]


def test_an_asset_younger_than_the_minimum_age_is_left_out() -> None:
    young = history("NUOVO", 10**6, listed_on=TODAY - timedelta(days=40))

    chosen = AssetUniverse(size=2, minimum_age_days=90).chosen([young, history("BTC", 1)], frozenset(), TODAY)

    assert [entry.asset for entry in chosen] == ["BTC"]


def test_an_asset_exactly_as_old_as_the_minimum_age_stays() -> None:
    aged = history("NUOVO", 10, listed_on=TODAY - timedelta(days=90))

    assert [entry.asset for entry in AssetUniverse(minimum_age_days=90).chosen([aged], frozenset(), TODAY)] == ["NUOVO"]


def test_an_asset_of_another_flow_is_left_out_and_the_next_takes_its_place() -> None:
    histories = [history("SOL", 300), history("BTC", 200), history("ETH", 100)]

    chosen = AssetUniverse(size=2).chosen(histories, frozenset({"SOL"}), TODAY)

    assert [entry.asset for entry in chosen] == ["BTC", "ETH"]


def test_the_update_names_the_assets_that_entered_and_left() -> None:
    at = datetime(2025, 12, 15, tzinfo=UTC)

    update = UniverseUpdate.following(("BTC", "ARB"), ("BTC", "SUI"), at)

    assert update == UniverseUpdate(at, ("BTC", "SUI"), ("SUI",), ("ARB",))
    assert update.next_update == datetime(2025, 12, 22, tzinfo=UTC)


@pytest.mark.parametrize(
    ("after", "following"),
    [
        (datetime(2025, 12, 15, tzinfo=UTC), datetime(2025, 12, 22, tzinfo=UTC)),
        (datetime(2025, 12, 15, 4, tzinfo=UTC), datetime(2025, 12, 22, tzinfo=UTC)),
        (datetime(2025, 12, 21, 23, 59, tzinfo=UTC), datetime(2025, 12, 22, tzinfo=UTC)),
        (datetime(2025, 12, 18, 12, tzinfo=UTC), datetime(2025, 12, 22, tzinfo=UTC)),
    ],
)
def test_the_next_update_is_the_first_monday_at_midnight_utc_after(after: datetime, following: datetime) -> None:
    assert next_universe_update(after) == following


def test_the_first_cycle_updates_the_universe() -> None:
    assert universe_due(None, datetime(2025, 12, 16, 10, tzinfo=UTC))


def test_the_first_cycle_from_monday_updates_the_universe_and_the_next_ones_do_not() -> None:
    last = datetime(2025, 12, 15, tzinfo=UTC)

    assert not universe_due(last, datetime(2025, 12, 21, 23, 59, tzinfo=UTC))
    assert universe_due(last, datetime(2025, 12, 22, tzinfo=UTC))
    assert not universe_due(datetime(2025, 12, 22, tzinfo=UTC), datetime(2025, 12, 23, tzinfo=UTC))


def test_a_flow_with_a_universe_needs_no_assets_to_leave_the_draft() -> None:
    configuration = replace(a_configuration(), assets=(), asset_universe=AssetUniverse())

    flow = a_flow(TenantId.new(), status=FlowStatus.STOPPED, configuration=configuration)

    assert flow.missing_assignment == ()


def test_a_flow_with_the_list_needs_its_assets() -> None:
    with pytest.raises(FlowAssignmentMissingError):
        a_flow(TenantId.new(), status=FlowStatus.STOPPED, configuration=replace(a_configuration(), assets=()))


def test_the_comparison_lists_the_universe_that_changed() -> None:
    before = a_configuration()

    assert differences(before, replace(before, asset_universe=AssetUniverse(34, 30, 90))) == (
        ConfigurationDifference(
            "universo automatico", "nessuno", "34 asset per volume di 30 giorni, quotati da almeno 90"
        ),
    )
