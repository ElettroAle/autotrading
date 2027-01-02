"""The flow of a cycle of a trial as the reading of it gives it, for the use cases that only hand it over."""

from dataclasses import replace
from decimal import Decimal

from autotrading.domain.flows.cycle_account import CycleAccount
from autotrading.domain.flows.cycle_flow import CycleFlow
from autotrading.domain.flows.flow_state import FlowState
from autotrading.domain.flows.selections import DEFAULT_WEIGHT, AdapterSelection, SourceSelection
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.support.trial_values import SINCE, a_classic_configuration, a_classic_flow

INDICATORS = SourceSelection("indicatori", (AdapterSelection("Hyperliquid", DEFAULT_WEIGHT, {}),))


def a_cycle_flow() -> CycleFlow:
    tenant = TenantId.new()
    flow = a_classic_flow(tenant, replace(a_classic_configuration(), sources=(INDICATORS,)))
    nothing = Decimal(0)
    return CycleFlow(
        tenant,
        flow,
        "prova",
        "prova",
        SINCE,
        CycleAccount("USDC", Decimal(500), (), Decimal(500)),
        FlowState(flow.id, "USDC", Decimal(500), (), nothing, nothing, nothing),
    )
