from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from typing import NotRequired, TypedDict, cast
from uuid import UUID

from sqlalchemy import ColumnElement, Connection, Engine, RowMapping, Select, and_, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from autotrading.adapters.outbound.sqlalchemy.source_correspondence import document_in_adapters
from autotrading.adapters.outbound.sqlalchemy.tables import flow_capital_changes, flow_universes, flow_versions, flows
from autotrading.application.agent.ports import ModelUse
from autotrading.application.flows.errors import (
    FlowAccountNotFoundError,
    FlowNameInUseError,
    FlowNotFoundError,
    FlowVersionNotFoundError,
)
from autotrading.application.flows.ports import FlowVersion
from autotrading.application.tenancy.errors import CrossTenantAccessError
from autotrading.domain.accounts.account_id import AccountId
from autotrading.domain.flows.asset_universe import AssetUniverse
from autotrading.domain.flows.capital_change import CapitalChange, CapitalChangeReason
from autotrading.domain.flows.classic_strategy_setup import ClassicStrategySetup
from autotrading.domain.flows.consecutive_loss_limit import ConsecutiveLossLimit, LossCountScope
from autotrading.domain.flows.cycle_interval import CycleInterval
from autotrading.domain.flows.cycle_schedule import CycleSchedule
from autotrading.domain.flows.cycle_start_time import CycleStartTime, text_of
from autotrading.domain.flows.execution_mode import ExecutionMode
from autotrading.domain.flows.flow import Flow, holder_of
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_memory import FlowMemory
from autotrading.domain.flows.flow_name import FlowName
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.free_capital import allocated_capital_of_account
from autotrading.domain.flows.minimum_confidence import MinimumConfidence
from autotrading.domain.flows.openings_resume import OpeningsResume
from autotrading.domain.flows.protection_defaults import ProtectionDefaults
from autotrading.domain.flows.risk_limits import RiskLimits
from autotrading.domain.flows.selections import (
    AdapterParameterValue,
    AdapterSelection,
    ModelParameterValue,
    ModelSelection,
    SourceSelection,
)
from autotrading.domain.flows.statistics_period import TimeWindow
from autotrading.domain.flows.strategy_kind import StrategyKind
from autotrading.domain.flows.strategy_parameter import value_text
from autotrading.domain.flows.trailing_stop import TrailingStop
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId

NAME_UNIQUE_IN_TENANT = "flows_name_unique_in_tenant"
ACCOUNT_OF_TENANT = "flows_account_of_tenant"
NOT_ARCHIVED = flows.c.status != FlowStatus.ARCHIVED.name.lower()


class _ModelDocument(TypedDict):
    name: str
    parameters: dict[str, dict[str, str]]


class _AdapterDocument(TypedDict):
    name: str
    weight: int
    # A list parameter is a JSON array (ADR parametri-delle-fonti-come-liste-libere).
    parameters: dict[str, int | list[int]]


class _SourceDocument(TypedDict):
    name: str
    adapters: list[_AdapterDocument]


class _RiskLimitsDocument(TypedDict):
    max_leverage: int
    max_margin_exposure_percent: str | None
    max_value_exposure_percent: str | None
    # Absent in the versions saved before the overall limits existed: no overall limit (R3.2.1).
    max_total_margin_exposure_percent: NotRequired[str | None]
    max_total_value_exposure_percent: NotRequired[str | None]


class _MemoryDocument(TypedDict):
    active: bool
    decisions: int
    days: int
    # Missing in the versions saved before them: 160 characters and only openings, closings and reversals (R5.3.5).
    text_length: NotRequired[int | None]
    all_decisions: NotRequired[bool]
    # Missing in the versions saved before them: off, so those versions stay as they are (R5.3.7).
    summary: NotRequired[bool]
    other_assets: NotRequired[bool]


class _TrailingStopDocument(TypedDict):
    distance_percent: str | None
    activation_percent: str | None
    breakeven_percent: str | None
    max_profit_in_context: bool


class _ConsecutiveLossLimitDocument(TypedDict):
    max_consecutive_losses: int
    loss_window_hours: int
    block_minutes: int
    count_scope: str


class _AssetUniverseDocument(TypedDict):
    size: int
    volume_days: int
    minimum_age_days: int


class _ClassicStrategyDocument(TypedDict):
    strategy: str
    # The values as text, so no number is rounded; null for an optional parameter left empty.
    parameters: dict[str, str | None]
    preset: str | None


class _ConfigurationDocument(TypedDict):
    """A configuration version as saved in JSON; a wrong shape fails while it is read."""

    assets: list[str]
    cycle_minutes: int
    # None for a flow that decides without a model (R7.1.1).
    model: _ModelDocument | None
    sources: list[_SourceDocument]
    instructions: str
    risk_limits: _RiskLimitsDocument
    # None only in the versions of a draft (ADR 0124).
    allocated_capital: str | None
    bring_to_minimum: NotRequired[bool]
    system_prompt: NotRequired[str | None]
    max_consecutive_failures: NotRequired[int | None]
    # Absent in the versions saved before the maximum losses existed: none, and the manual resume (R3.2.2).
    max_daily_loss_percent: NotRequired[str | None]
    max_drawdown_percent: NotRequired[str | None]
    openings_resume: NotRequired[str]
    # Every version has them: the migration gave the versions saved before a stop loss of 5% (R3.1.2).
    default_stop_loss_percent: str
    default_take_profit_percent: str | None
    # Every version has it: the migration gave the versions saved before none (R3.1.4).
    minimum_confidence: int | None
    # Every version has it: the migration gave the versions saved before it off, with 10 decisions and 30 days (R5.3.4).
    memory: _MemoryDocument
    # Absent in the versions saved before it: no stop that follows the price, and no new version for them (R5.5.1).
    trailing_stop: NotRequired[_TrailingStopDocument]
    # Absent in the versions saved before it, null without the limit: no block, and no new version for them (R5.5.2).
    consecutive_loss_limit: NotRequired[_ConsecutiveLossLimitDocument | None]
    # Absent in the versions saved before it: the option off, and no new version for them (R5.5.5).
    account_exposure_for_agent: NotRequired[bool]
    # Absent in the versions saved before it: the option off, and no new version for them (R5.5.6).
    fees_for_agent: NotRequired[bool]
    # Absent in the versions saved before it: the option off, and no new version for them (R5.4.1).
    partial_close: NotRequired[bool]
    # Absent in the versions saved before the start time: none, the cycles start from the start of the flow (R1.1.9).
    cycle_start_time: NotRequired[str | None]
    # Absent in the versions saved before the universe, null with the list: the assets are the list (R7.2.4).
    asset_universe: NotRequired[_AssetUniverseDocument | None]
    # Absent in the versions saved before the kinds of strategy: discretionary, and no new version for them (R7.1.1).
    strategy_kind: NotRequired[str]
    classic_strategy: NotRequired[_ClassicStrategyDocument | None]


class SqlAlchemyFlowRepositoryAdapter:
    """Bound to the tenant of the request: every transaction declares it, and row level security does the rest."""

    def __init__(self, engine: Engine, tenant_id: TenantId) -> None:
        self._engine = engine
        self._tenant_id = tenant_id

    def flow_on(self, account_id: UUID, asset: str) -> str | None:
        """The flow the verification procedure keeps off the asset of the account (ADR 0075)."""
        return holder_of(self.list(), account_id, asset)

    def list(self) -> list[Flow]:
        with self._transaction() as connection:
            return [flow_of(row) for row in connection.execute(flows_in_force().order_by(flows.c.name)).mappings()]

    def exists(self, flow_id: UUID) -> bool:
        """For the cycles (ADR 0046): the flow belongs to the tenant of the request."""
        return any(flow.id.value == flow_id for flow in self.list())

    def model_uses(self) -> tuple[ModelUse, ...]:
        """For the agent (R1.4.1, ADR 0087): every flow with the provider of its model and whether it runs."""
        return tuple(
            ModelUse(flow.name.value, provider, flow.status.not_stopped)
            for flow in self.list()
            if (provider := flow.model_provider) is not None
        )

    def allocated_capital(self, account_id: AccountId) -> Decimal:
        """For the list of the accounts (R2.2.1, ADR 0126): what the flows not archived of the account hold."""
        return allocated_capital_of_account(account_id.value, self.list())

    def get(self, flow_id: FlowId) -> Flow:
        with self._transaction() as connection:
            row = connection.execute(flows_in_force().where(flows.c.id == flow_id.value)).mappings().one_or_none()
        if row is None:
            raise FlowNotFoundError
        return flow_of(row)

    def version(self, flow_id: FlowId, number: int) -> FlowConfiguration:
        query = select(*VERSION_COLUMNS).where(
            flow_versions.c.flow_id == flow_id.value, flow_versions.c.version == number
        )
        self.get(flow_id)
        with self._transaction() as connection:
            row = connection.execute(query).mappings().one_or_none()
        if row is None:
            raise FlowVersionNotFoundError(number)
        return _configuration_in(row)

    def versions(self, flow_id: FlowId) -> tuple[FlowVersion, ...]:
        query = (
            select(flow_versions.c.version, flow_versions.c.created_at)
            .where(flow_versions.c.flow_id == flow_id.value)
            .order_by(flow_versions.c.version.desc())
        )
        self.get(flow_id)
        with self._transaction() as connection:
            rows = connection.execute(query).all()
        return tuple(FlowVersion(number, created_at) for number, created_at in rows)

    def change_status(self, flow: Flow) -> None:
        statement = update(flows).where(flows.c.id == flow.id.value).values(status=flow.status.name.lower())
        with self._transaction() as connection:
            changed = connection.execute(statement).rowcount
        if not changed:
            raise FlowNotFoundError

    def rename(self, flow: Flow) -> None:
        if flow.tenant_id != self._tenant_id:
            raise CrossTenantAccessError
        statement = update(flows).where(flows.c.id == flow.id.value).values(name=flow.name.value)
        try:
            with self._transaction() as connection:
                changed = connection.execute(statement).rowcount
        except IntegrityError as error:
            # Another flow took the name after the use case checked it.
            if NAME_UNIQUE_IN_TENANT in str(error.orig):
                raise FlowNameInUseError from error
            raise
        if not changed:
            raise FlowNotFoundError

    def add_version(self, flow: Flow) -> None:
        if flow.tenant_id != self._tenant_id:
            raise CrossTenantAccessError
        self.get(flow.id)
        with self._transaction() as connection:
            connection.execute(insert(flow_versions).values(_version_row_of(flow)))

    def add_capital_change(self, flow: Flow, change: CapitalChange) -> None:
        if flow.tenant_id != self._tenant_id:
            raise CrossTenantAccessError
        self.get(flow.id)
        with self._transaction() as connection:
            # A cash-out that keeps the capital records the change on the version in force (R3.4.1).
            if change.new != change.previous:
                connection.execute(insert(flow_versions).values(_version_row_of(flow)))
            connection.execute(
                insert(flow_capital_changes).values(
                    flow_id=flow.id.value,
                    tenant_id=flow.tenant_id.value,
                    changed_at=change.changed_at,
                    previous_capital=change.previous,
                    new_capital=change.new,
                    user_id=change.user_id.value,
                    version=flow.configuration.version,
                    reason=change.reason.value,
                    amount=change.amount,
                    value_before=change.value_before,
                    cashed_profit=change.cashed_profit,
                )
            )

    def capital_changes_of(self, flow_ids: Iterable[FlowId]) -> Mapping[FlowId, tuple[CapitalChange, ...]]:
        query = (
            select(flow_capital_changes)
            .where(_changes_within(flow_ids, TimeWindow()))
            .order_by(flow_capital_changes.c.changed_at, flow_capital_changes.c.id)
        )
        with self._transaction() as connection:
            rows = connection.execute(query).mappings().all()
        changes: dict[FlowId, tuple[CapitalChange, ...]] = {}
        for row in rows:
            change = _change_of(row)
            changes[change.flow_id] = (*changes.get(change.flow_id, ()), change)
        return changes

    def add_assignment(self, flow: Flow) -> None:
        """The account of the draft and its new version in one transaction: a draft never has one without the other."""
        if flow.tenant_id != self._tenant_id:
            raise CrossTenantAccessError
        self.get(flow.id)
        statement = update(flows).where(flows.c.id == flow.id.value).values(account_id=flow.account_id)
        try:
            with self._transaction() as connection:
                connection.execute(statement)
                connection.execute(insert(flow_versions).values(_version_row_of(flow)))
        except IntegrityError as error:
            # The account was removed after the use case read it: the draft has no account to start on.
            if ACCOUNT_OF_TENANT in str(error.orig):
                raise FlowAccountNotFoundError from error
            raise

    def capital_changes(self, flow_ids: Iterable[FlowId], window: TimeWindow, limit: int) -> tuple[CapitalChange, ...]:
        query = (
            select(flow_capital_changes)
            .where(_changes_within(flow_ids, window))
            .order_by(flow_capital_changes.c.changed_at.desc(), flow_capital_changes.c.id.desc())
            .limit(limit)
        )
        with self._transaction() as connection:
            rows = connection.execute(query).mappings().all()
        return tuple(_change_of(row) for row in rows)

    def count_capital_changes(self, flow_ids: Iterable[FlowId], window: TimeWindow) -> int:
        query = select(func.count()).select_from(flow_capital_changes).where(_changes_within(flow_ids, window))
        with self._transaction() as connection:
            return int(connection.execute(query).scalar_one())

    def name_in_use(self, name: FlowName) -> bool:
        query = select(func.count()).select_from(flows).where(NOT_ARCHIVED, flows.c.name == name.value)
        with self._transaction() as connection:
            return bool(connection.execute(query).scalar_one())

    def add(self, flow: Flow) -> None:
        if flow.tenant_id != self._tenant_id:
            raise CrossTenantAccessError
        try:
            with self._transaction() as connection:
                connection.execute(insert(flows).values(_row_of(flow)))
                connection.execute(insert(flow_versions).values(_version_row_of(flow)))
        except IntegrityError as error:
            if NAME_UNIQUE_IN_TENANT in str(error.orig):
                raise FlowNameInUseError from error
            # The account was removed after the use case read it: the flow has no account to run on.
            if ACCOUNT_OF_TENANT in str(error.orig):
                raise FlowAccountNotFoundError from error
            raise

    @contextmanager
    def _transaction(self) -> Iterator[Connection]:
        with self._engine.begin() as connection:
            # Local to the transaction: a pooled connection never carries the tenant of a previous request.
            connection.execute(select(func.set_config("app.tenant_id", str(self._tenant_id.value), True)))
            yield connection


# The assets of the latest update of the automatic universe of a flow, read beside its version in force.
UNIVERSE_ASSETS = "universe_assets"

# What a configuration version is read from: its number, its document and the execution in its own columns.
VERSION_COLUMNS = (
    flow_versions.c.version,
    flow_versions.c.configuration,
    flow_versions.c.execution,
    flow_versions.c.limit_wait_minutes,
)


def flows_in_force() -> Select[tuple[object, ...]]:
    """Every flow with its configuration version in force: the highest number it has, and the assets of the latest
    update of its automatic universe, if any (R7.2.4)."""
    current = (
        select(flow_versions.c.flow_id, func.max(flow_versions.c.version).label("version"))
        .group_by(flow_versions.c.flow_id)
        .subquery()
    )
    universe_assets = (
        select(flow_universes.c.assets)
        .where(flow_universes.c.flow_id == flows.c.id)
        .order_by(flow_universes.c.updated_at.desc())
        .limit(1)
        .correlate(flows)
        .scalar_subquery()
        .label(UNIVERSE_ASSETS)
    )
    return (
        select(flows, *VERSION_COLUMNS, universe_assets)
        .join(current, current.c.flow_id == flows.c.id)
        .join(
            flow_versions,
            (flow_versions.c.flow_id == current.c.flow_id) & (flow_versions.c.version == current.c.version),
        )
    )


def _row_of(flow: Flow) -> dict[str, object]:
    return {
        "id": flow.id.value,
        "tenant_id": flow.tenant_id.value,
        "account_id": flow.account_id,
        "name": flow.name.value,
        "status": flow.status.name.lower(),
    }


def _version_row_of(flow: Flow) -> dict[str, object]:
    configuration = flow.configuration
    return {
        "flow_id": flow.id.value,
        "tenant_id": flow.tenant_id.value,
        "version": configuration.version,
        "configuration": document_of(configuration),
        "execution": configuration.execution.value,
        "limit_wait_minutes": configuration.limit_wait_minutes,
    }


def document_of(configuration: FlowConfiguration) -> dict[str, object]:
    """The configuration as JSON: amounts and parameters as text, so no number is rounded.

    The execution and its wait are not in the document: they have their own columns (ADR
    esecuzione-a-limite-nella-configurazione-del-flusso).
    """
    limits = configuration.risk_limits
    return {
        "assets": list(configuration.assets),
        "cycle_minutes": configuration.cycle_interval.minutes,
        "model": _model_document(configuration.model),
        "sources": [
            {
                "name": source.name,
                "adapters": [
                    {
                        "name": adapter.name,
                        "weight": adapter.weight,
                        "parameters": _adapter_parameters_document(adapter.parameters),
                    }
                    for adapter in source.adapters
                ],
            }
            for source in configuration.sources
        ],
        "instructions": configuration.instructions,
        "risk_limits": {
            "max_leverage": limits.max_leverage,
            "max_margin_exposure_percent": _text(limits.max_margin_exposure_percent),
            "max_value_exposure_percent": _text(limits.max_value_exposure_percent),
            "max_total_margin_exposure_percent": _text(limits.max_total_margin_exposure_percent),
            "max_total_value_exposure_percent": _text(limits.max_total_value_exposure_percent),
        },
        "allocated_capital": _text(configuration.allocated_capital),
        "bring_to_minimum": configuration.bring_to_minimum,
        "system_prompt": configuration.system_prompt,
        "max_consecutive_failures": configuration.max_consecutive_failures,
        "max_daily_loss_percent": _text(configuration.max_daily_loss_percent),
        "max_drawdown_percent": _text(configuration.max_drawdown_percent),
        "openings_resume": configuration.openings_resume.value,
        "default_stop_loss_percent": str(configuration.protection_defaults.stop_loss_percent),
        "default_take_profit_percent": _text(configuration.protection_defaults.take_profit_percent),
        "minimum_confidence": None
        if configuration.minimum_confidence is None
        else configuration.minimum_confidence.value,
        "memory": {
            "active": configuration.memory.active,
            "decisions": configuration.memory.decisions,
            "days": configuration.memory.days,
            "text_length": configuration.memory.text_length,
            "all_decisions": configuration.memory.all_decisions,
            "summary": configuration.memory.summary,
            "other_assets": configuration.memory.other_assets,
        },
        "trailing_stop": _trailing_stop_document(configuration.trailing_stop),
        "consecutive_loss_limit": _consecutive_loss_limit_document(configuration.consecutive_loss_limit),
        "account_exposure_for_agent": configuration.account_exposure_for_agent,
        "fees_for_agent": configuration.fees_for_agent,
        "partial_close": configuration.partial_close,
        "cycle_start_time": text_of(configuration.cycle_start_time),
        "asset_universe": _universe_document(configuration.asset_universe),
        "strategy_kind": configuration.strategy_kind.value,
        "classic_strategy": _classic_strategy_document(configuration.assigned_classic_strategy),
    }


def _model_document(model: ModelSelection | None) -> _ModelDocument | None:
    if model is None:
        return None
    return {"name": model.name, "parameters": _texts(model.parameters)}


def _model_of(document: _ModelDocument | None) -> ModelSelection | None:
    if document is None:
        return None
    return ModelSelection(document["name"], {key: _parameter(value) for key, value in document["parameters"].items()})


def _classic_strategy_document(strategy: ClassicStrategySetup | None) -> _ClassicStrategyDocument | None:
    if strategy is None:
        return None
    return {
        "strategy": strategy.strategy_key,
        "parameters": {key: value_text(value) for key, value in strategy.values.items()},
        "preset": strategy.preset,
    }


def _classic_strategy_of(document: _ClassicStrategyDocument | None) -> ClassicStrategySetup | None:
    if document is None:
        return None
    return ClassicStrategySetup.of(document["strategy"], document["parameters"], document["preset"])


def configuration_of(
    version: int,
    saved: Mapping[str, object],
    execution: str = ExecutionMode.MARKET.value,
    limit_wait_minutes: int | None = None,
) -> FlowConfiguration:
    """The configuration of a document with the execution of its columns; a document alone reads at market, as the
    versions saved before the execution do (R1.5.6).
    """
    # A version saved before the adapters reads in their model, so history, differences and restore see only it.
    document = cast("_ConfigurationDocument", document_in_adapters(saved))
    limits = document["risk_limits"]
    return FlowConfiguration(
        version=version,
        assets=tuple(document["assets"]),
        cycle_interval=CycleInterval(document["cycle_minutes"]),
        model=_model_of(document["model"]),
        sources=tuple(
            SourceSelection(
                source["name"],
                tuple(
                    AdapterSelection(adapter["name"], adapter["weight"], _adapter_parameters_of(adapter["parameters"]))
                    for adapter in source["adapters"]
                ),
            )
            for source in document["sources"]
        ),
        instructions=document["instructions"],
        risk_limits=RiskLimits(
            limits["max_leverage"],
            _decimal(limits["max_margin_exposure_percent"]),
            _decimal(limits["max_value_exposure_percent"]),
            _decimal(limits.get("max_total_margin_exposure_percent")),
            _decimal(limits.get("max_total_value_exposure_percent")),
        ),
        allocated_capital=_decimal(document["allocated_capital"]),
        # Versions saved before the option existed read with it off, its default (ADR 0051).
        bring_to_minimum=document.get("bring_to_minimum", False),
        # Versions saved before the system prompt existed follow the default of the platform (R1.4.8).
        system_prompt=document.get("system_prompt"),
        # Versions saved before the maximum existed have none: the flow keeps trying at every cycle (R3.2.4).
        max_consecutive_failures=document.get("max_consecutive_failures"),
        max_daily_loss_percent=_decimal(document.get("max_daily_loss_percent")),
        max_drawdown_percent=_decimal(document.get("max_drawdown_percent")),
        openings_resume=OpeningsResume(document.get("openings_resume", OpeningsResume.MANUAL.value)),
        protection_defaults=ProtectionDefaults(
            Decimal(document["default_stop_loss_percent"]), _decimal(document["default_take_profit_percent"])
        ),
        minimum_confidence=MinimumConfidence.optional(document["minimum_confidence"]),
        memory=FlowMemory(**document["memory"]),
        trailing_stop=_trailing_stop_of(document.get("trailing_stop")),
        consecutive_loss_limit=_consecutive_loss_limit_of(document.get("consecutive_loss_limit")),
        account_exposure_for_agent=document.get("account_exposure_for_agent", False),
        fees_for_agent=document.get("fees_for_agent", False),
        partial_close=document.get("partial_close", False),
        execution=ExecutionMode(execution),
        limit_wait_minutes=limit_wait_minutes,
        cycle_start_time=_start_time_in(document),
        asset_universe=_universe_of(document.get("asset_universe")),
        strategy_kind=StrategyKind.named(document.get("strategy_kind")),
        classic_strategy=_classic_strategy_of(document.get("classic_strategy")),
    )


def schedule_in(anchor: datetime, saved: Mapping[str, object]) -> CycleSchedule:
    """The cycles of a saved version from the anchor: every interval, on the grid of its start time if it has one
    (R1.2.1, R1.1.9)."""
    document = cast("_ConfigurationDocument", saved)
    return CycleSchedule(anchor, CycleInterval(document["cycle_minutes"]).duration, _start_time_in(document))


def _start_time_in(document: _ConfigurationDocument) -> CycleStartTime | None:
    """None for a version saved before the start time existed (ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca: in
    the document, no column of its own)."""
    return CycleStartTime.optional(document.get("cycle_start_time"))


def _configuration_in(row: RowMapping) -> FlowConfiguration:
    return configuration_of(row["version"], row["configuration"], row["execution"], row["limit_wait_minutes"])


def flow_of(row: RowMapping) -> Flow:
    return Flow(
        FlowId(row["id"]),
        TenantId(row["tenant_id"]),
        row["account_id"],
        FlowName(row["name"]),
        FlowStatus[row["status"].upper()],
        _with_universe_assets(_configuration_in(row), row.get(UNIVERSE_ASSETS)),
    )


def _with_universe_assets(configuration: FlowConfiguration, universe_assets: list[str] | None) -> FlowConfiguration:
    """A flow with the universe trades the assets of its latest update; before the first one, the list it had (ADR
    universo-automatico-degli-asset-per-volume)."""
    if configuration.asset_universe is None or universe_assets is None:
        return configuration
    return replace(configuration, assets=tuple(universe_assets))


def _universe_document(universe: AssetUniverse | None) -> _AssetUniverseDocument | None:
    if universe is None:
        return None
    return {"size": universe.size, "volume_days": universe.volume_days, "minimum_age_days": universe.minimum_age_days}


def _universe_of(document: _AssetUniverseDocument | None) -> AssetUniverse | None:
    if document is None:
        return None
    return AssetUniverse(document["size"], document["volume_days"], document["minimum_age_days"])


def _trailing_stop_document(trailing: TrailingStop) -> _TrailingStopDocument:
    return {
        "distance_percent": _text(trailing.distance_percent),
        "activation_percent": _text(trailing.activation_percent),
        "breakeven_percent": _text(trailing.breakeven_percent),
        "max_profit_in_context": trailing.max_profit_in_context,
    }


def _trailing_stop_of(document: _TrailingStopDocument | None) -> TrailingStop:
    if document is None:
        return TrailingStop()
    return TrailingStop(
        _decimal(document["distance_percent"]),
        _decimal(document["activation_percent"]),
        _decimal(document["breakeven_percent"]),
        document["max_profit_in_context"],
    )


def _consecutive_loss_limit_document(limit: ConsecutiveLossLimit | None) -> _ConsecutiveLossLimitDocument | None:
    if limit is None:
        return None
    return {
        "max_consecutive_losses": limit.max_consecutive_losses,
        "loss_window_hours": limit.loss_window_hours,
        "block_minutes": limit.block_minutes,
        "count_scope": limit.count_scope.value,
    }


def _consecutive_loss_limit_of(document: _ConsecutiveLossLimitDocument | None) -> ConsecutiveLossLimit | None:
    if document is None:
        return None
    return ConsecutiveLossLimit(
        document["max_consecutive_losses"],
        document["loss_window_hours"],
        document["block_minutes"],
        LossCountScope(document["count_scope"]),
    )


def _texts(parameters: Mapping[str, ModelParameterValue]) -> dict[str, dict[str, str]]:
    # The kind is kept, so a number written as text never comes back as a choice.
    return {
        key: {"number": str(value)} if isinstance(value, Decimal) else {"choice": value}
        for key, value in parameters.items()
    }


def _parameter(value: Mapping[str, str]) -> ModelParameterValue:
    return Decimal(value["number"]) if "number" in value else value["choice"]


def _adapter_parameters_document(parameters: Mapping[str, AdapterParameterValue]) -> dict[str, int | list[int]]:
    return {key: list(value) if isinstance(value, tuple) else value for key, value in parameters.items()}


def _adapter_parameters_of(document: Mapping[str, int | list[int]]) -> dict[str, AdapterParameterValue]:
    return {key: tuple(value) if isinstance(value, list) else value for key, value in document.items()}


def _text(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _decimal(value: str | None) -> Decimal | None:
    return None if value is None else Decimal(value)


def _changes_within(flow_ids: Iterable[FlowId], window: TimeWindow) -> ColumnElement[bool]:
    conditions: list[ColumnElement[bool]] = [flow_capital_changes.c.flow_id.in_([each.value for each in flow_ids])]
    if window.since is not None:
        conditions.append(flow_capital_changes.c.changed_at >= window.since)
    if window.until is not None:
        conditions.append(flow_capital_changes.c.changed_at < window.until)
    return and_(*conditions)


def _change_of(row: RowMapping) -> CapitalChange:
    return CapitalChange(
        FlowId(row["flow_id"]),
        row["changed_at"],
        Decimal(row["previous_capital"]),
        Decimal(row["new_capital"]),
        UserId(row["user_id"]),
        CapitalChangeReason(row["reason"]),
        Decimal(row["amount"]),
        value_before=_decimal(row["value_before"]),
        cashed_profit=Decimal(row["cashed_profit"]),
    )
