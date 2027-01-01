from dataclasses import dataclass, replace

from autotrading.application.accounts.get_account import find_account
from autotrading.application.accounts.ports import (
    AccountQuotasPort,
    AccountRepositoryPort,
    AccountStatePort,
    SharedHoldingPort,
)
from autotrading.domain.accounts.account_id import AccountId
from autotrading.domain.accounts.account_state import AccountState
from autotrading.domain.accounts.shared_position import AccountQuota, SharedPosition


@dataclass(frozen=True, slots=True)
class ReadAccountStateCommand:
    account_id: AccountId


class ReadAccountStateUseCase:
    """The live state of an account of the tenant, read by the worker that holds the private key (R0.2.2, ADR 0021).

    The account is looked up here first, so an account of another tenant never leaves the API (R0.1.3). The assets its
    flows share come with the quota of each flow (R1.1.10).
    """

    def __init__(
        self, accounts: AccountRepositoryPort, account_state: AccountStatePort, quotas: AccountQuotasPort
    ) -> None:
        self._accounts = accounts
        self._account_state = account_state
        self._quotas = quotas

    def execute(self, command: ReadAccountStateCommand) -> AccountState:
        account = find_account(self._accounts, command.account_id)
        state = self._account_state.read_state(account.id)
        holdings = self._quotas.execute(account.id.value, state.positions)
        return replace(state, shared=tuple(_shared_position(holding) for holding in holdings))


def _shared_position(holding: SharedHoldingPort) -> SharedPosition:
    quotas = tuple(
        AccountQuota.of((quota.flow_id, quota.flow_name), quota.size, quota.entry_price, quota.leverage)
        for quota in holding.quotas
    )
    return SharedPosition.of(holding.asset, holding.size, quotas)
