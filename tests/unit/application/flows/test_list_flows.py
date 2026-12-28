"""The flows of the tenant, in use or archived, and only those of a kind of strategy when one is asked for (R1.1.6,
R7.1.1)."""

from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

from autotrading.application.flows.list_flows import ListFlowsUseCase
from autotrading.domain.flows.classic_strategy_setup import ClassicStrategySetup
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.risk_limits import RiskLimits
from autotrading.domain.flows.strategy_kind import StrategyKind
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.support.flows import a_configuration, a_flow

TENANT = TenantId(uuid4())
# Enough assets for the strong and the weak of the preset together.
ASSETS = tuple(f"A{index:02d}" for index in range(1, 11))


def flows() -> ListFlowsUseCase:
    repository = InMemoryFlowRepositoryAdapter(FlowStore(), TENANT)
    classic = replace(
        a_configuration(assets=ASSETS),
        strategy_kind=StrategyKind.CLASSIC,
        classic_strategy=ClassicStrategySetup.of("forza_relativa", {}, "14 giorni, 34 asset, 5 contro 5"),
        model=None,
        risk_limits=RiskLimits(3, Decimal(10)),
    )
    repository.add(a_flow(TENANT, name="beta", configuration=classic))
    repository.add(a_flow(TENANT, name="alfa"))
    repository.add(a_flow(TENANT, name="gamma", status=FlowStatus.ARCHIVED))
    return ListFlowsUseCase(repository)


def test_without_a_kind_every_flow_in_use_is_listed_by_name() -> None:
    assert [flow.name.value for flow in flows().execute()] == ["alfa", "beta"]


def test_with_a_kind_only_the_flows_of_that_kind_are_listed() -> None:
    use_case = flows()

    assert [flow.name.value for flow in use_case.execute(kind=StrategyKind.CLASSIC)] == ["beta"]
    assert [flow.name.value for flow in use_case.execute(kind=StrategyKind.DISCRETIONARY)] == ["alfa"]


def test_the_archived_flows_are_listed_apart() -> None:
    assert [flow.name.value for flow in flows().execute(archived=True)] == ["gamma"]
