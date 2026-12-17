from dataclasses import replace
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, RowMapping, Table, func, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from autotrading.adapters.outbound.sqlalchemy.account_repository import SqlAlchemyAccountRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_repository import SqlAlchemyFlowRepositoryAdapter, document_of
from autotrading.adapters.outbound.sqlalchemy.tables import flow_versions, flows
from autotrading.adapters.outbound.sqlalchemy.tenant_repository import SqlAlchemyTenantRepositoryAdapter
from autotrading.application.agent.ports import ModelUse
from autotrading.application.flows.errors import (
    FlowAccountNotFoundError,
    FlowNameInUseError,
    FlowNotFoundError,
    FlowVersionNotFoundError,
)
from autotrading.application.tenancy.errors import CrossTenantAccessError
from autotrading.domain.accounts.account_id import AccountId
from autotrading.domain.accounts.sealed_credentials import SealedCredentials
from autotrading.domain.flows.execution_mode import ExecutionMode
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_name import FlowName
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.flow_strategy import FlowStrategy
from autotrading.domain.flows.risk_limits import RiskLimits
from autotrading.domain.flows.selections import ModelSelection
from autotrading.domain.tenancy.tenant import Tenant
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId
from tests.support.accounts import an_account
from tests.support.flows import a_configuration, a_flow
from tests.support.source_selections import a_source

pytestmark = pytest.mark.integration


def a_draft(tenant_id: TenantId) -> Flow:
    """A draft with the strategy alone, as an imported file makes it (R2.5.2)."""
    return Flow.drafted(tenant_id, FlowName("importato"), FlowStrategy.of(a_configuration()))


def configured(draft: Flow, account_id: UUID) -> Flow:
    """The draft with account, capital and assets, as the editor saves it."""
    with_account = draft.with_assignment(account_id, Decimal(200))
    return with_account.reconfigured(replace(with_account.configuration, assets=("SOL",)))


def new_account(database: Engine) -> tuple[TenantId, UUID]:
    tenant = Tenant.found_for(UserId(f"oid-{uuid4()}"))
    SqlAlchemyTenantRepositoryAdapter(database).add(tenant)
    account = an_account(tenant.id, f"conto-{uuid4()}", SealedCredentials(1, b"\x00sealed"))
    SqlAlchemyAccountRepositoryAdapter(database, tenant.id).add(account)
    return tenant.id, account.id.value


def rows_of(database: Engine, table: Table, tenant_id: TenantId | None) -> list[RowMapping]:
    # A query written without any tenant filter: only row level security stands between tenants.
    with database.begin() as connection:
        if tenant_id is not None:
            connection.execute(select(func.set_config("app.tenant_id", str(tenant_id.value), True)))
        return list(connection.execute(select(table)).mappings())


def test_a_saved_flow_reads_back_with_its_whole_configuration(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    configuration = replace(
        a_configuration(assets=("BTC", "ETH"), allocated_capital=Decimal("400.50")),
        model=ModelSelection("openrouter/deepseek-chat", {"temperature": Decimal("0.70"), "reasoning_effort": "alto"}),
        sources=(a_source("notizie", 7, {"hours": 6}), a_source("indicatori", parameters={"tendenza_giorni": (7, 30)})),
        instructions="prudente",
        risk_limits=RiskLimits(3, None, Decimal("12.5")),
    )
    flow = a_flow(tenant_id, account_id=account_id, configuration=configuration)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)

    repository.add(flow)

    assert repository.list() == [flow]


def test_the_execution_and_its_wait_are_saved_in_the_columns_of_each_version(database: Engine) -> None:
    # R1.5.6, ADR esecuzione-a-limite-nella-configurazione-del-flusso.
    tenant_id, account_id = new_account(database)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    flow = a_flow(tenant_id, account_id=account_id)
    repository.add(flow)
    at_limit = flow.reconfigured(replace(flow.configuration, execution=ExecutionMode.LIMIT, limit_wait_minutes=10))

    repository.add_version(at_limit)

    assert repository.get(flow.id) == at_limit
    assert repository.list() == [at_limit]
    assert repository.version(flow.id, 1) == flow.configuration
    assert repository.version(flow.id, 2) == at_limit.configuration
    assert [
        (row["version"], row["execution"], row["limit_wait_minutes"])
        for row in sorted(rows_of(database, flow_versions, tenant_id), key=lambda row: row["version"])
    ] == [(1, "market", None), (2, "limit", 10)]


def test_the_flows_are_listed_by_name_with_their_status(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    for name, status in (("gamma", FlowStatus.PAUSED), ("alfa", FlowStatus.STOPPED), ("beta", FlowStatus.ACTIVE)):
        repository.add(a_flow(tenant_id, name=name, status=status, account_id=account_id))

    assert [(flow.name.value, flow.status) for flow in repository.list()] == [
        ("alfa", FlowStatus.STOPPED),
        ("beta", FlowStatus.ACTIVE),
        ("gamma", FlowStatus.PAUSED),
    ]


def test_the_list_carries_the_latest_version_of_each_flow(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    flow = a_flow(tenant_id, account_id=account_id)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    repository.add(flow)
    second = replace(flow.configuration, version=2, allocated_capital=Decimal(250))
    with database.begin() as connection:
        connection.execute(select(func.set_config("app.tenant_id", str(tenant_id.value), True)))
        connection.execute(
            flow_versions.insert().values(
                flow_id=flow.id.value,
                tenant_id=tenant_id.value,
                version=2,
                configuration={**document_of(flow.configuration), "allocated_capital": "250"},
            )
        )

    assert [listed.configuration for listed in repository.list()] == [second]


def test_the_cycles_find_only_the_flows_of_the_tenant(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    other_tenant, other_account = new_account(database)
    flow = a_flow(tenant_id, account_id=account_id)
    foreign = a_flow(other_tenant, account_id=other_account)
    SqlAlchemyFlowRepositoryAdapter(database, tenant_id).add(flow)
    SqlAlchemyFlowRepositoryAdapter(database, other_tenant).add(foreign)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)

    assert (repository.exists(flow.id.value), repository.exists(foreign.id.value)) == (True, False)
    assert not repository.exists(uuid4())


def test_the_agent_sees_each_flow_with_the_provider_of_its_model_and_whether_it_runs(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    for name, status in (("alfa", FlowStatus.ACTIVE), ("beta", FlowStatus.STOPPED)):
        repository.add(a_flow(tenant_id, name=name, status=status, account_id=account_id))

    assert repository.model_uses() == (
        ModelUse("alfa", "openrouter", running=True),
        ModelUse("beta", "openrouter", running=False),
    )


def test_the_allocated_capital_of_an_account_sums_its_flows_not_archived_of_the_tenant_only(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    other_tenant, other_account = new_account(database)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    for name, status, capital in (
        ("alfa", FlowStatus.ACTIVE, Decimal(300)),
        ("beta", FlowStatus.STOPPED, Decimal(200)),
        ("gamma", FlowStatus.ARCHIVED, Decimal(700)),
    ):
        configuration = a_configuration(allocated_capital=capital)
        repository.add(a_flow(tenant_id, name=name, status=status, account_id=account_id, configuration=configuration))
    SqlAlchemyFlowRepositoryAdapter(database, other_tenant).add(a_flow(other_tenant, account_id=other_account))

    assert repository.allocated_capital(AccountId(account_id)) == Decimal(500)
    assert repository.allocated_capital(AccountId(other_account)) == Decimal(0)


def test_a_name_is_in_use_only_by_a_flow_not_archived(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    repository.add(a_flow(tenant_id, name="alfa", account_id=account_id))
    repository.add(a_flow(tenant_id, name="beta", status=FlowStatus.ARCHIVED, account_id=account_id))

    assert repository.name_in_use(FlowName("alfa"))
    assert not repository.name_in_use(FlowName("beta"))
    repository.add(a_flow(tenant_id, name="beta", account_id=account_id))


def test_a_new_name_is_saved_without_a_new_version(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    flow = a_flow(tenant_id, name="alfa", account_id=account_id)
    repository.add(flow)

    repository.rename(flow.renamed(FlowName("beta")))

    assert repository.get(flow.id) == flow.renamed(FlowName("beta"))
    assert len(rows_of(database, flow_versions, tenant_id)) == 1


def test_the_database_refuses_the_name_of_another_flow(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    repository.add(a_flow(tenant_id, name="alfa", account_id=account_id))
    beta = a_flow(tenant_id, name="beta", account_id=account_id)
    repository.add(beta)

    with pytest.raises(FlowNameInUseError):
        repository.rename(beta.renamed(FlowName("alfa")))

    assert repository.get(beta.id) == beta


def test_a_flow_never_saved_is_not_renamed(database: Engine) -> None:
    tenant_id, _ = new_account(database)

    with pytest.raises(FlowNotFoundError):
        SqlAlchemyFlowRepositoryAdapter(database, tenant_id).rename(a_flow(tenant_id))


def test_the_database_refuses_a_second_flow_with_the_same_name(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    repository.add(a_flow(tenant_id, name="alfa", account_id=account_id))

    with pytest.raises(FlowNameInUseError):
        repository.add(a_flow(tenant_id, name="alfa", account_id=account_id))

    assert len(rows_of(database, flows, tenant_id)) == 1
    assert len(rows_of(database, flow_versions, tenant_id)) == 1


def test_a_tenant_never_sees_nor_adds_the_flows_of_another(database: Engine) -> None:
    anna, anna_account = new_account(database)
    bruno, _ = new_account(database)
    SqlAlchemyFlowRepositoryAdapter(database, anna).add(a_flow(anna, name="alfa", account_id=anna_account))
    bruno_flows = SqlAlchemyFlowRepositoryAdapter(database, bruno)

    assert bruno_flows.list() == []
    assert not bruno_flows.name_in_use(FlowName("alfa"))
    with pytest.raises(CrossTenantAccessError):
        bruno_flows.add(a_flow(anna, name="beta", account_id=anna_account))
    assert rows_of(database, flows, bruno) == []
    assert rows_of(database, flow_versions, bruno) == []
    assert len(rows_of(database, flows, anna)) == 1


def test_a_flow_cannot_run_on_the_account_of_another_tenant(database: Engine) -> None:
    _, anna_account = new_account(database)
    bruno, _ = new_account(database)

    with pytest.raises(FlowAccountNotFoundError):
        SqlAlchemyFlowRepositoryAdapter(database, bruno).add(a_flow(bruno, account_id=anna_account))

    assert rows_of(database, flows, bruno) == []


def test_a_configuration_version_is_never_changed_nor_deleted(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    SqlAlchemyFlowRepositoryAdapter(database, tenant_id).add(a_flow(tenant_id, account_id=account_id))

    for statement in ("UPDATE flow_versions SET version = 9", "DELETE FROM flow_versions"):
        with database.begin() as connection:
            connection.execute(select(func.set_config("app.tenant_id", str(tenant_id.value), True)))
            with pytest.raises(ProgrammingError, match="permission denied"):
                connection.execute(text(statement))


def test_a_flow_is_read_by_its_id_with_the_version_in_force(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    flow = a_flow(tenant_id, account_id=account_id)
    repository.add(flow)
    repository.add(a_flow(tenant_id, name="beta", account_id=account_id))
    second = flow.reconfigured(a_configuration(assets=("ETH",)))

    repository.add_version(second)

    assert repository.get(flow.id) == second
    assert repository.version(flow.id, 1) == flow.configuration
    assert repository.version(flow.id, 2) == second.configuration
    assert len(rows_of(database, flow_versions, tenant_id)) == 3


def test_the_versions_are_listed_newest_first_with_when_each_was_saved(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    flow = a_flow(tenant_id, account_id=account_id)
    repository.add(flow)
    repository.add_version(flow.reconfigured(a_configuration(assets=("ETH",))))

    versions = repository.versions(flow.id)

    assert [version.number for version in versions] == [2, 1]
    assert versions[0].created_at >= versions[1].created_at
    assert all(version.created_at.tzinfo is not None for version in versions)
    with pytest.raises(FlowNotFoundError):
        SqlAlchemyFlowRepositoryAdapter(database, new_account(database)[0]).versions(flow.id)


def test_a_status_change_is_saved(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    flow = a_flow(tenant_id, account_id=account_id)
    repository.add(flow)

    repository.change_status(replace(flow, status=FlowStatus.ARCHIVED))

    assert repository.get(flow.id).status == FlowStatus.ARCHIVED
    assert not repository.name_in_use(flow.name)


def test_a_flow_or_version_missing_or_of_another_tenant_is_not_found(database: Engine) -> None:
    anna, anna_account = new_account(database)
    bruno, _ = new_account(database)
    flow = a_flow(anna, account_id=anna_account)
    SqlAlchemyFlowRepositoryAdapter(database, anna).add(flow)
    bruno_flows = SqlAlchemyFlowRepositoryAdapter(database, bruno)

    for action in (
        lambda: bruno_flows.get(flow.id),
        lambda: bruno_flows.version(flow.id, 1),
        lambda: bruno_flows.change_status(replace(flow, tenant_id=bruno, status=FlowStatus.ACTIVE)),
        lambda: bruno_flows.add_version(replace(flow, tenant_id=bruno)),
        lambda: bruno_flows.get(FlowId.new()),
    ):
        with pytest.raises(FlowNotFoundError):
            action()
    with pytest.raises(CrossTenantAccessError):
        bruno_flows.add_version(flow)
    with pytest.raises(FlowVersionNotFoundError):
        SqlAlchemyFlowRepositoryAdapter(database, anna).version(flow.id, 2)
    assert SqlAlchemyFlowRepositoryAdapter(database, anna).get(flow.id) == flow


def test_the_flow_on_an_asset_of_the_account_is_the_active_or_paused_one_of_the_tenant(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    btc = a_configuration(assets=("BTC",))
    repository.add(a_flow(tenant_id, name="fermo", status=FlowStatus.STOPPED, account_id=account_id, configuration=btc))
    repository.add(a_flow(tenant_id, name="alfa", status=FlowStatus.PAUSED, account_id=account_id, configuration=btc))
    other_tenant, _ = new_account(database)

    assert repository.flow_on(account_id, "BTC") == "alfa"
    assert repository.flow_on(account_id, "ETH") is None
    assert SqlAlchemyFlowRepositoryAdapter(database, other_tenant).flow_on(account_id, "BTC") is None


def test_a_copy_is_saved_with_account_and_capital_without_assets_and_reads_back(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    original = a_flow(tenant_id, account_id=account_id)
    draft = original.duplicated()
    repository.add(original)

    repository.add(draft)

    assert repository.get(draft.id) == draft
    assert repository.name_in_use(draft.name)


def test_an_assignment_saves_the_account_of_the_draft_with_its_next_version(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    draft = a_draft(tenant_id)
    repository.add(draft)
    assigned = configured(draft, account_id)

    repository.add_assignment(assigned)

    assert repository.get(draft.id) == assigned
    assert repository.version(draft.id, 1) == draft.configuration


def test_an_assignment_on_the_account_of_another_tenant_is_refused(database: Engine) -> None:
    tenant_id, _ = new_account(database)
    _, stranger_account = new_account(database)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    draft = a_draft(tenant_id)
    repository.add(draft)

    with pytest.raises(FlowAccountNotFoundError):
        repository.add_assignment(configured(draft, stranger_account))

    assert repository.get(draft.id) == draft


def test_the_database_refuses_a_flow_out_of_draft_without_account(database: Engine) -> None:
    tenant_id, _ = new_account(database)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    draft = a_draft(tenant_id)
    repository.add(draft)

    with pytest.raises(IntegrityError, match="flows_account_outside_draft"):
        stop_without_account(database, tenant_id, draft.id)


def stop_without_account(database: Engine, tenant_id: TenantId, flow_id: FlowId) -> None:
    with database.begin() as connection:
        connection.execute(select(func.set_config("app.tenant_id", str(tenant_id.value), True)))
        connection.execute(text("UPDATE flows SET status = 'stopped' WHERE id = :id"), {"id": flow_id.value})


def test_a_draft_archived_keeps_no_account(database: Engine) -> None:
    tenant_id, _ = new_account(database)
    repository = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    draft = a_draft(tenant_id)
    repository.add(draft)

    repository.change_status(draft.archived())

    assert repository.get(draft.id) == draft.archived()
