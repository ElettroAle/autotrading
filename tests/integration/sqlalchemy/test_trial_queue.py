"""The queue of the worker as the composition root builds it, on the real database with the role of the application:
the market is the only thing the test decides (R4.2.1, ADR coda-delle-prove-nel-worker).
"""

import threading
from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import Engine

from autotrading import bootstrap
from autotrading.adapters.outbound.libsodium.provider_key_opener import SodiumProviderKeyOpenerAdapter
from autotrading.adapters.outbound.sqlalchemy.account_repository import SqlAlchemyAccountRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_repository import SqlAlchemyFlowRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.tenant_repository import SqlAlchemyTenantRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.trial_repository import SqlAlchemyTrialRepositoryAdapter
from autotrading.domain.accounts.sealed_credentials import SealedCredentials
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.trial import (
    Trial,
    TrialChanges,
    TrialId,
    TrialPeriod,
    TrialStatus,
    TrialSubject,
    TrialTerms,
)
from autotrading.domain.tenancy.tenant import Tenant
from autotrading.domain.tenancy.user_id import UserId
from tests.fakes.trial_market_history import FakeTrialMarketHistoryAdapter
from tests.support.accounts import an_account
from tests.support.trials import FIRST_OCTOBER, NOW, THIRD_OCTOBER, Trials

pytestmark = pytest.mark.integration


def test_a_queued_trial_is_run_and_saved_by_the_worker(database: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    history = FakeTrialMarketHistoryAdapter(drift={"BTC": Decimal(100), "ETH": Decimal("-0.5")})
    monkeypatch.setattr(bootstrap, "hyperliquid_trial_adapters", lambda: history)
    example = Trials()
    flow, trial = _a_queued_trial(database, example.add_flow())
    trials = SqlAlchemyTrialRepositoryAdapter(database, flow.tenant_id)

    polling = bootstrap.worker_trials(
        database, (SodiumProviderKeyOpenerAdapter({}), "dev"), ({}, example.platform.source_systems)
    )
    stopping = threading.Event()
    runner = threading.Thread(target=polling.run, args=(stopping,))
    runner.start()
    for _ in range(600):
        if trials.get(trial.id).status not in {TrialStatus.QUEUED, TrialStatus.RUNNING}:
            break
        stopping.wait(0.1)
    stopping.set()
    runner.join(30)

    done = trials.get(trial.id)
    assert (done.status, done.cycles_done, done.failure) == (TrialStatus.COMPLETED, 48, None)
    assert len(trials.results(trial.id).equity) == 49
    assert len(trials.cycles(trial.id, 0, 50)) == 48


def _a_queued_trial(database: Engine, example: Flow) -> tuple[Flow, Trial]:
    tenant = Tenant.found_for(UserId(f"oid-{uuid4()}"))
    SqlAlchemyTenantRepositoryAdapter(database).add(tenant)
    account = an_account(tenant.id, f"conto-{uuid4()}", SealedCredentials(1, b"\x00sealed"))
    SqlAlchemyAccountRepositoryAdapter(database, tenant.id).add(account)
    flow = replace(example, id=FlowId.new(), tenant_id=tenant.id, account_id=account.id.value)
    SqlAlchemyFlowRepositoryAdapter(database, tenant.id).add(flow)
    trial = Trial(
        TrialId.new(),
        tenant.id,
        TrialSubject(flow.id, flow.name.value, flow.configuration.version),
        TrialChanges(),
        TrialPeriod(FIRST_OCTOBER, THIRD_OCTOBER),
        TrialTerms(Decimal(1000)),
        60,
        48,
        NOW,
    )
    SqlAlchemyTrialRepositoryAdapter(database, tenant.id).add(trial)
    return flow, trial
