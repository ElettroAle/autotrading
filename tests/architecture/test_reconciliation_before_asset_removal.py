"""ADR-riconciliazione-prima-di-togliere-un-asset-dal-flusso: the refusal of an asset with a position is decided only
after the ledger of the account is recorded, and on the position the ledger expects as well as on the account.
"""

import ast

from tests.support.architecture import SOURCE_ROOT, SourceModule, source_modules

REFUSAL = "AssetWithOpenPositionError"

# The refusal decided on the account alone: a closing by hand not recorded yet is left to no flow (Bug 834).
ON_THE_ACCOUNT_ALONE = """
class ModifyFlowUseCase:
    def _require_removed_without_position(self, flow, removed):
        open_assets = self._removal.activity.execute(flow.assigned_account_id).open_assets
        held = tuple(asset for asset in removed if asset in open_assets)
        if held:
            raise AssetWithOpenPositionError(held)
"""
# The ledger read before it is recorded: the closing by hand is still out of it.
TOTALS_BEFORE_THE_RECORDING = """
class ModifyFlowUseCase:
    def _require_removed_without_position(self, flow, removed):
        totals = self._removal.ledger.totals_of((flow.id,))
        self._removal.recording.record(flow.assigned_account_id)
        raise AssetWithOpenPositionError(removed)
"""
RECORDED_FIRST = """
class ModifyFlowUseCase:
    def _require_removed_without_position(self, flow, removed):
        self._removal.recording.record(flow.assigned_account_id)
        totals = self._removal.ledger.totals_of((flow.id,))
        raise AssetWithOpenPositionError(removed)
"""


def called_lines(function: ast.FunctionDef, method: str) -> list[int]:
    return [
        node.lineno
        for node in ast.walk(function)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == method
    ]


def refusals(module: SourceModule) -> list[ast.FunctionDef]:
    """The functions of the application that refuse the removal of an asset with a position."""
    if not module.path.startswith("application/"):
        return []
    return [
        node
        for node in ast.walk(module.tree)
        if isinstance(node, ast.FunctionDef)
        and any(
            isinstance(raised, ast.Raise) and REFUSAL in ast.unparse(raised.exc or raised) for raised in ast.walk(node)
        )
    ]


def refused_without_recording(module: SourceModule) -> list[str]:
    """Every refusal not preceded by the recording of the ledger and its reading, as path and line."""
    found = []
    for function in refusals(module):
        recorded, read = called_lines(function, "record"), called_lines(function, "totals_of")
        if not recorded or not read or min(read) < min(recorded):
            found.append(f"src/autotrading/{module.path}:{function.lineno}")
    return found


def test_adr_riconciliazione_prima_di_togliere_un_asset_the_ledger_is_recorded_before_the_refusal() -> None:
    modules = source_modules(SOURCE_ROOT)

    found = [location for module in modules for location in refused_without_recording(module)]

    assert [function.name for module in modules for function in refusals(module)] == [
        "_require_removed_without_position"
    ]
    assert found == [], (
        "prima di rifiutare un asset con posizione si registra il registro del conto (LedgerRecordingPort.record) "
        f"e poi se ne leggono i totali (FlowLedgerPort.totals_of): {found}"
    )


def test_adr_riconciliazione_prima_di_togliere_un_asset_a_refusal_on_the_account_alone_is_found() -> None:
    module = SourceModule.parse("application/flows/modify_flow.py", ON_THE_ACCOUNT_ALONE)

    assert refused_without_recording(module) == ["src/autotrading/application/flows/modify_flow.py:3"]


def test_adr_riconciliazione_prima_di_togliere_un_asset_totals_read_before_the_recording_are_found() -> None:
    module = SourceModule.parse("application/flows/modify_flow.py", TOTALS_BEFORE_THE_RECORDING)

    assert refused_without_recording(module) == ["src/autotrading/application/flows/modify_flow.py:3"]


def test_adr_riconciliazione_prima_di_togliere_un_asset_the_ledger_recorded_first_is_not_found() -> None:
    module = SourceModule.parse("application/flows/modify_flow.py", RECORDED_FIRST)

    assert refused_without_recording(module) == []
