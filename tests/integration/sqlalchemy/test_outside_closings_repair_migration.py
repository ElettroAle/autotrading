"""ADR riparazione-delle-chiusure-doppie-fuori-dalla-piattaforma: a closing outside the platform recorded for an opening
the platform had closed already leaves the history of its flow, in every tenant; a true closing outside the platform
stays, and a second run changes nothing (Bug 825).
"""

from pathlib import Path

import pytest

from autotrading.domain.flows.closed_position import CloseReason
from tests.support.doubled_closings import (
    CLOSED_BY_THE_CYCLE_AT,
    a_flow_of_a_new_tenant,
    closed_by_the_cycle,
    closed_outside_later,
    history_of,
    record,
    recorded_again_outside,
    statistics_of,
)
from tests.support.postgres import database_migrated_to

pytestmark = pytest.mark.integration

BEFORE_THE_REPAIR = "0068"


def test_the_closings_recorded_twice_leave_the_history_of_every_tenant(tmp_path: Path) -> None:
    with database_migrated_to(tmp_path, BEFORE_THE_REPAIR) as (database, migrate_the_rest):
        studio, other = a_flow_of_a_new_tenant(database, "Studio 2"), a_flow_of_a_new_tenant(database, "alfa")
        for flow in (studio, other):
            record(database, closed_by_the_cycle(flow, "LINK"), recorded_again_outside(flow, "LINK"))
        record(database, closed_by_the_cycle(studio, "DOGE"), recorded_again_outside(studio, "DOGE"))

        migrate_the_rest()

        assert sorted(history_of(database, studio)) == [
            ("DOGE", CloseReason.AGENT, CLOSED_BY_THE_CYCLE_AT),
            ("LINK", CloseReason.AGENT, CLOSED_BY_THE_CYCLE_AT),
        ]
        assert history_of(database, other) == [("LINK", CloseReason.AGENT, CLOSED_BY_THE_CYCLE_AT)]
        assert (statistics_of(database, studio).operations, statistics_of(database, other).operations) == (2, 1)


def test_a_true_closing_outside_the_platform_stays(tmp_path: Path) -> None:
    with database_migrated_to(tmp_path, BEFORE_THE_REPAIR) as (database, migrate_the_rest):
        flow = a_flow_of_a_new_tenant(database, "alfa")
        later = closed_outside_later(flow)
        record(database, closed_by_the_cycle(flow), recorded_again_outside(flow), later)

        migrate_the_rest()

        assert history_of(database, flow) == [
            ("LINK", CloseReason.OUTSIDE_PLATFORM, later.closing.at),
            ("LINK", CloseReason.AGENT, CLOSED_BY_THE_CYCLE_AT),
        ]


def test_a_closing_outside_of_another_asset_or_flow_with_the_same_opening_instant_stays(tmp_path: Path) -> None:
    with database_migrated_to(tmp_path, BEFORE_THE_REPAIR) as (database, migrate_the_rest):
        flow, other = a_flow_of_a_new_tenant(database, "alfa"), a_flow_of_a_new_tenant(database, "beta")
        record(database, closed_by_the_cycle(flow, "LINK"), recorded_again_outside(flow, "AAVE"))
        record(database, recorded_again_outside(other, "LINK"))

        migrate_the_rest()

        assert [(asset, reason) for asset, reason, _ in history_of(database, flow)] == [
            ("AAVE", CloseReason.OUTSIDE_PLATFORM),
            ("LINK", CloseReason.AGENT),
        ]
        assert [(asset, reason) for asset, reason, _ in history_of(database, other)] == [
            ("LINK", CloseReason.OUTSIDE_PLATFORM)
        ]


def test_a_second_run_of_the_repair_changes_nothing(tmp_path: Path) -> None:
    with database_migrated_to(tmp_path, BEFORE_THE_REPAIR) as (database, migrate_the_rest):
        flow = a_flow_of_a_new_tenant(database, "alfa")
        record(database, closed_by_the_cycle(flow), recorded_again_outside(flow))

        migrate_the_rest(again_from=BEFORE_THE_REPAIR)

        assert history_of(database, flow) == [("LINK", CloseReason.AGENT, CLOSED_BY_THE_CYCLE_AT)]
