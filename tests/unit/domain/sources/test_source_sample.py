from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from autotrading.domain.sources.errors import InvalidSourceSampleError
from autotrading.domain.sources.market_snapshot import OPEN_INTEREST
from autotrading.domain.sources.source_sample import CycleReference, SourceSample, SourceValue, samples_of_instant

PLANNED = datetime(2026, 11, 12, 10, 0, tzinfo=UTC)
REFERENCE = datetime(2026, 11, 12, 9, 45, tzinfo=UTC)
COLLECTED = datetime(2026, 11, 12, 10, 0, 3, tzinfo=UTC)
CYCLE = CycleReference(uuid4(), PLANNED)


def test_a_sample_keeps_the_value_with_its_reference_and_its_collection() -> None:
    values = {"prezzo": "100"}

    sample = SourceSample.of(CYCLE, ("indicatori", "Hyperliquid"), "BTC", SourceValue(REFERENCE, values), COLLECTED)

    assert sample == SourceSample(CYCLE, "indicatori", "Hyperliquid", "BTC", REFERENCE, COLLECTED, {"prezzo": "100"})


def test_a_sample_owns_a_copy_of_the_values() -> None:
    values = {"prezzo": "100"}

    sample = SourceSample.of(CYCLE, ("indicatori", "Hyperliquid"), "BTC", SourceValue(REFERENCE, values), COLLECTED)
    values["prezzo"] = "200"

    assert sample.values == {"prezzo": "100"}


@pytest.mark.parametrize(
    ("planned", "reference", "collected"),
    [
        (PLANNED.replace(tzinfo=None), REFERENCE, COLLECTED),
        (PLANNED, REFERENCE.replace(tzinfo=None), COLLECTED),
        (PLANNED, REFERENCE, COLLECTED.replace(tzinfo=None)),
    ],
)
def test_an_instant_without_time_zone_is_a_defect(planned: datetime, reference: datetime, collected: datetime) -> None:
    with pytest.raises(InvalidSourceSampleError, match="valore raccolto non valido") as raised:
        SourceSample(CycleReference(CYCLE.flow_id, planned), "notizie", "RSS", None, reference, collected, {})

    assert raised.value.status_code == 500


def test_the_values_of_an_instant_are_those_of_the_latest_cycle_in_force_collected_in_time() -> None:
    hour = timedelta(hours=1)
    at = datetime(2026, 10, 1, 10, tzinfo=UTC)

    def sample(planned: datetime, collected: datetime) -> SourceSample:
        return SourceSample(CycleReference(uuid4(), planned), "notizie", "RSS", None, planned, collected, {})

    older = sample(at - hour / 2, at - hour / 2)
    latest = sample(at - hour / 6, at - hour / 6 + timedelta(seconds=30))
    late = sample(at, at + timedelta(seconds=61))
    future = sample(at + hour / 6, at + hour / 6)
    too_old = sample(at - hour, at - hour)

    assert samples_of_instant((older, latest, late, future, too_old), at, hour) == (latest,)
    punctual = sample(at, at + timedelta(seconds=60))
    assert samples_of_instant((latest, punctual), at, hour) == (punctual,)
    assert samples_of_instant((too_old, future), at, hour) == ()


def test_a_sample_read_from_the_past_has_no_open_interest() -> None:
    values = {"prezzo": "100", OPEN_INTEREST: "0"}
    sample = SourceSample.of(CYCLE, ("indicatori", "Hyperliquid"), "BTC", SourceValue(REFERENCE, values), COLLECTED)

    known = sample.as_known_in_the_past()

    assert known == SourceSample(CYCLE, "indicatori", "Hyperliquid", "BTC", REFERENCE, COLLECTED, {"prezzo": "100"})
