"""ADR-valore-dei-flussi-registrato-dal-controllo-dei-conti: the values between the cycles are written from the reading
the reconciliation already made, through a port of their own, in a table apart, and no statistic reads them.
ADR-curva-dell-equity-dettagliata-con-i-cicli-marcati: the detailed curve is one use case, its points are thinned in the
domain, and the limit of the points is said there alone.
"""

import re

from tests.support.architecture import SOURCE_ROOT

PORT = "EquityReadingRepositoryPort"
TABLE = "equity_readings"


def modules_naming(folder: str, word: str) -> set[str]:
    return {
        path.relative_to(SOURCE_ROOT).as_posix()
        for path in (SOURCE_ROOT / folder).rglob("*.py")
        if re.search(rf"\b{word}\b", path.read_text(encoding="utf-8"))
    }


def test_adr_valore_dei_flussi_only_the_check_writes_the_values_and_only_the_curve_reads_them() -> None:
    assert modules_naming("application", PORT) == {
        "application/flows/ports.py",
        "application/flows/record_flow_values.py",
        "application/flows/read_flow_equity.py",
    }
    assert modules_naming("application", "RecordFlowValuesUseCase") == {
        "application/flows/record_flow_values.py",
        "application/flows/reconcile_open_accounts.py",
    }


def test_adr_valore_dei_flussi_the_recording_asks_nothing_to_the_exchange() -> None:
    source = (SOURCE_ROOT / "application/flows/record_flow_values.py").read_text(encoding="utf-8")

    ports = set(re.findall(r"\b\w+Port\b", source))

    assert ports == {"FlowRepositoryPort", "FlowLedgerPort", PORT}


def test_adr_valore_dei_flussi_the_values_stay_in_a_table_of_their_own() -> None:
    assert modules_naming("adapters/outbound", TABLE) == {
        "adapters/outbound/sqlalchemy/equity_reading_repository.py",
        "adapters/outbound/sqlalchemy/tables.py",
    }


def test_adr_curva_dettagliata_the_limit_of_the_points_is_a_rule_of_the_domain_alone() -> None:
    assert modules_naming("", "MAX_CURVE_POINTS") == {"domain/flows/equity_curve.py"}


def test_adr_curva_dettagliata_the_api_and_the_tools_read_the_curve_from_the_same_use_case() -> None:
    assert modules_naming("adapters/inbound", "ReadFlowEquityCommand") == {
        "adapters/inbound/api/equity.py",
        "adapters/inbound/mcp/reading_tools.py",
    }
