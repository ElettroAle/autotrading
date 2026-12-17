"""The closings of a flow recorded twice before ADR
chiusure-fuori-dalla-piattaforma-riconosciute-sulle-righe-del-registro, as the history of Studio 2 kept them on
4 December 2026, for the scenario and the integration test of their repair (Bug 825, ADR
riparazione-delle-chiusure-doppie-fuori-dalla-piattaforma).
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import Engine

from autotrading.adapters.outbound.sqlalchemy.account_repository import SqlAlchemyAccountRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.closed_position_repository import (
    SqlAlchemyClosedPositionRepositoryAdapter,
)
from autotrading.adapters.outbound.sqlalchemy.flow_repository import SqlAlchemyFlowRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.tenant_repository import SqlAlchemyTenantRepositoryAdapter
from autotrading.domain.accounts.sealed_credentials import SealedCredentials
from autotrading.domain.flows.closed_position import ClosedPosition, CloseReason, PositionEnd
from autotrading.domain.flows.closed_position_filter import ClosedPositionFilter
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_cost import FlowCost
from autotrading.domain.flows.flow_statistics import FlowStatistics
from autotrading.domain.flows.statistics_period import TimeWindow
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.tenancy.tenant import Tenant
from autotrading.domain.tenancy.user_id import UserId
from tests.support.accounts import an_account
from tests.support.flows import a_flow

OPENED_AT = datetime(2026, 12, 4, 6, 3, 12, 410000, tzinfo=UTC)
CLOSED_BY_THE_CYCLE_AT = datetime(2026, 12, 4, 8, 20, 47, 520000, tzinfo=UTC)
RECORDED_AGAIN_AT = datetime(2026, 12, 4, 8, 20, 56, 908000, tzinfo=UTC)
OPEN_PRICE = Decimal("13.42")
HISTORY_PAGE = 50


def a_flow_of_a_new_tenant(database: Engine, name: str) -> Flow:
    """A flow of its own tenant and account, saved in the database."""
    tenant = Tenant.found_for(UserId(f"oid-{uuid4()}"))
    SqlAlchemyTenantRepositoryAdapter(database).add(tenant)
    account = an_account(tenant.id, f"conto-{uuid4()}", SealedCredentials(1, b"\x00sealed"))
    SqlAlchemyAccountRepositoryAdapter(database, tenant.id).add(account)
    flow = a_flow(tenant.id, name=name, account_id=account.id.value)
    SqlAlchemyFlowRepositoryAdapter(database, tenant.id).add(flow)
    return flow


def a_closing(
    flow: Flow,
    reason: CloseReason,
    closed_at: datetime,
    *,
    asset: str = "LINK",
    opened_at: datetime = OPENED_AT,
    close_price: Decimal = Decimal("13.61"),
    realized_pnl: Decimal = Decimal("2.4"),
    fees: Decimal = Decimal("0.12"),
) -> ClosedPosition:
    return ClosedPosition(
        tenant_id=flow.tenant_id,
        flow_id=flow.id,
        asset=asset,
        side=TradeSide.LONG,
        leverage=3,
        margin=Decimal(40),
        opening=PositionEnd(OPEN_PRICE, opened_at, opened_at),
        closing=PositionEnd(close_price, closed_at),
        fees=fees,
        reason=reason,
        realized_pnl=realized_pnl,
    )


def closed_by_the_cycle(flow: Flow, asset: str = "LINK") -> ClosedPosition:
    return a_closing(flow, CloseReason.AGENT, CLOSED_BY_THE_CYCLE_AT, asset=asset)


def recorded_again_outside(flow: Flow, asset: str = "LINK") -> ClosedPosition:
    """The same opening closed again outside the platform, as the reconciliation running at the same time recorded it:
    at the price it was opened at, result 0, about half the fees."""
    return a_closing(
        flow,
        CloseReason.OUTSIDE_PLATFORM,
        RECORDED_AGAIN_AT,
        asset=asset,
        close_price=OPEN_PRICE,
        realized_pnl=Decimal(0),
        fees=Decimal("0.06"),
    )


def closed_outside_later(flow: Flow, asset: str = "LINK") -> ClosedPosition:
    """A true closing outside the platform of another opening of the flow on the same asset."""
    reopened_at = RECORDED_AGAIN_AT + timedelta(hours=1)
    return a_closing(
        flow,
        CloseReason.OUTSIDE_PLATFORM,
        reopened_at + timedelta(minutes=40),
        asset=asset,
        opened_at=reopened_at,
        realized_pnl=Decimal(0),
    )


def record(database: Engine, *positions: ClosedPosition) -> None:
    for position in positions:
        SqlAlchemyClosedPositionRepositoryAdapter(database, position.tenant_id).add(position)


def history_of(database: Engine, flow: Flow) -> list[tuple[str, CloseReason, datetime]]:
    """The first page of the history of the flow, newest first, as the user reads it."""
    positions = SqlAlchemyClosedPositionRepositoryAdapter(database, flow.tenant_id).matching(
        flow.id, ClosedPositionFilter(), 0, HISTORY_PAGE
    )
    return [(position.asset, position.reason, position.closing.at) for position in positions]


def statistics_of(database: Engine, flow: Flow) -> FlowStatistics:
    """The statistics of the flow over its whole life, from its closed positions."""
    positions = SqlAlchemyClosedPositionRepositoryAdapter(database, flow.tenant_id).closed_within(flow.id, TimeWindow())
    return FlowStatistics.of(positions, FlowCost.of(()))
