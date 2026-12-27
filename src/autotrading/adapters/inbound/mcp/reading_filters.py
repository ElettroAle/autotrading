"""The filters of the readings of a flow, in any combination (R6.4.4), and the parameters of the list of today of an
automatic universe (R7.2.4), as the readings of the API take them."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from autotrading.application.flows.preview_asset_universe import PreviewAssetUniverseCommand
from autotrading.domain.flows.closed_position_filter import ClosedPositionFilter
from autotrading.domain.flows.cycle_filter import CycleFilter
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.operations import OperationCursor, OperationsQuery


@dataclass(frozen=True)
class ClosedPositionFilters:
    """asset; side: long o short; result: vinta o persa, dal PnL al netto delle commissioni; since e until: ISO 8601."""

    asset: str | None = None
    side: str | None = None
    result: str | None = None
    since: datetime | None = None
    until: datetime | None = None

    def criteria(self) -> ClosedPositionFilter:
        return ClosedPositionFilter.named(self.asset, self.side, self.result, self.since, self.until)


@dataclass(frozen=True)
class CycleFilters:
    """outcome: concluso o fallito; decision: apertura, chiusura, mantenimento o nessuna; since e until: ISO 8601."""

    outcome: str | None = None
    decision: str | None = None
    since: datetime | None = None
    until: datetime | None = None

    def criteria(self) -> CycleFilter:
        return CycleFilter.named(self.outcome, self.decision, self.since, self.until)


@dataclass(frozen=True)
class OperationFilters:
    """asset; since incluso e until escluso: istanti ISO 8601."""

    asset: str | None = None
    since: datetime | None = None
    until: datetime | None = None

    def query(self, after: OperationCursor | None) -> OperationsQuery:
        return OperationsQuery(self.asset, self.since, self.until, after)


@dataclass(frozen=True)
class UniverseParameters:
    """size: numero di asset; volume_days: giorni di volume; minimum_age_days: età minima in giorni; non dati, i
    predefiniti."""

    size: int | None = None
    volume_days: int | None = None
    minimum_age_days: int | None = None

    def command(self, account_id: UUID, flow_id: UUID | None) -> PreviewAssetUniverseCommand:
        flow = None if flow_id is None else FlowId(flow_id)
        return PreviewAssetUniverseCommand(account_id, self.size, self.volume_days, self.minimum_age_days, flow)
