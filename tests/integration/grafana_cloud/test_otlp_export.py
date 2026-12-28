"""Grafana Cloud for real, with made-up credentials: its OTLP endpoint refuses the export of traces, metrics and logs
with 401, and the telemetry goes on as its rule says: the service emits and flushes without an error and without
waiting, and the token is in no record (ADR telemetria-opentelemetry-verso-grafana-cloud, ADR
test-di-integrazione-degli-adapter-di-sistemi-esterni).

The providers are built as the composition builds them but not installed: the providers of OpenTelemetry are global
and the other tests of the process keep theirs.
"""

import logging
from collections.abc import Iterator

import pytest
from opentelemetry.instrumentation.logging.handler import LoggingHandler

from autotrading.adapters.outbound.grafana_cloud.telemetry import (
    TelemetryProviders,
    basic_authorization,
    otlp_providers,
    telemetry_resource,
)

pytestmark = pytest.mark.integration

# A public OTLP gateway of Grafana Cloud: it authenticates every export, so a made-up stack is refused.
GRAFANA_ENDPOINT = "https://otlp-gateway-prod-eu-west-2.grafana.net/otlp"
MADE_UP_INSTANCE = "1"
MADE_UP_TOKEN = "glc_made-up-token-of-the-autotrading-tests"  # noqa: S105 - refused by Grafana Cloud
EXPORTERS = "opentelemetry.exporter.otlp.proto.http"
REFUSAL = "code: 401"


@pytest.fixture
def providers() -> Iterator[TelemetryProviders]:
    resource = telemetry_resource("autotrading-integration", "1.0.0", "dev")
    built = otlp_providers(GRAFANA_ENDPOINT, basic_authorization(MADE_UP_INSTANCE, MADE_UP_TOKEN), resource)
    yield built
    for provider in built:
        provider.shutdown()


@pytest.fixture
def refusals(caplog: pytest.LogCaptureFixture) -> Iterator[pytest.LogCaptureFixture]:
    with caplog.at_level(logging.ERROR, logger=EXPORTERS):
        yield caplog


@pytest.fixture
def operations(providers: TelemetryProviders) -> Iterator[logging.Logger]:
    """A logger of the platform whose records go to the logs of the providers, as the composition wires the root."""
    operations = logging.getLogger("autotrading.integration")
    handler = LoggingHandler(level=logging.INFO, logger_provider=providers[2])
    operations.addHandler(handler)
    yield operations
    operations.removeHandler(handler)


def _refused(refusals: pytest.LogCaptureFixture, exporter: str) -> list[str]:
    return [
        record.getMessage()
        for record in refusals.records
        if record.name == f"{EXPORTERS}.{exporter}" and REFUSAL in record.getMessage()
    ]


def test_the_traces_refused_by_grafana_cloud_leave_the_service_going(
    providers: TelemetryProviders, refusals: pytest.LogCaptureFixture
) -> None:
    tracer, _, _ = providers

    with tracer.get_tracer("autotrading.integration").start_as_current_span("prova"):
        pass
    flushed = tracer.force_flush()

    assert flushed
    assert _refused(refusals, "trace_exporter")
    assert MADE_UP_TOKEN not in refusals.text


def test_the_metrics_refused_by_grafana_cloud_leave_the_service_going(
    providers: TelemetryProviders, refusals: pytest.LogCaptureFixture
) -> None:
    _, meter, _ = providers

    meter.get_meter("autotrading.integration").create_counter("prove").add(1)
    flushed = meter.force_flush()

    assert flushed
    assert _refused(refusals, "metric_exporter")
    assert MADE_UP_TOKEN not in refusals.text


def test_the_logs_refused_by_grafana_cloud_leave_the_service_going(
    providers: TelemetryProviders, operations: logging.Logger, refusals: pytest.LogCaptureFixture
) -> None:
    _, _, logger = providers

    operations.warning("prova di esportazione")
    flushed = logger.force_flush()

    assert flushed
    assert _refused(refusals, "_log_exporter")
    assert MADE_UP_TOKEN not in refusals.text
