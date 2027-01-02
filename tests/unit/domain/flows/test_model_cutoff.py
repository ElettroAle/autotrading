"""Whether a model may already know the period of a trial (R4.2.5)."""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from autotrading.domain.flows.model_cutoff import NO_NOTICE, UNKNOWN_CUTOFF, CutoffNotice, CutoffOrigin, ModelCutoff

CATALOG, DECLARED = date(2026, 7, 1), date(2026, 3, 1)


@pytest.mark.parametrize(
    ("catalog", "declared", "expected"),
    [
        (CATALOG, DECLARED, ModelCutoff(CATALOG, CutoffOrigin.CATALOG)),
        (None, DECLARED, ModelCutoff(DECLARED, CutoffOrigin.USER)),
        (None, None, None),
    ],
)
def test_the_catalog_wins_over_the_user_and_nobody_may_know(
    catalog: date | None, declared: date | None, expected: ModelCutoff | None
) -> None:
    assert ModelCutoff.of(catalog, declared) == expected


def test_a_period_that_starts_before_the_cutoff_is_potentially_tainted() -> None:
    cutoff = ModelCutoff(CATALOG, CutoffOrigin.CATALOG)

    notice = CutoffNotice.over(cutoff, datetime(2026, 6, 30, 23, tzinfo=UTC))

    assert notice == CutoffNotice(
        True, "potenzialmente viziata: il periodo inizia prima del cutoff del modello, 1 luglio 2026"
    )


@pytest.mark.parametrize(
    "since",
    [
        datetime(2026, 7, 1, tzinfo=UTC),
        datetime(2026, 8, 1, tzinfo=UTC),
        # Still 30 June in the zone of the user, already 1 July in UTC.
        datetime(2026, 6, 30, 23, tzinfo=timezone(timedelta(hours=-2))),
    ],
)
def test_a_period_from_the_cutoff_on_has_nothing_to_warn_of(since: datetime) -> None:
    assert CutoffNotice.over(ModelCutoff(CATALOG, CutoffOrigin.USER), since) == NO_NOTICE


def test_an_unknown_cutoff_asks_for_caution() -> None:
    notice = CutoffNotice.over(None, datetime(2026, 10, 1, tzinfo=UTC))

    assert notice == CutoffNotice(False, UNKNOWN_CUTOFF)
