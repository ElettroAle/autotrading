from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from autotrading.application.accounts.errors import (
    AccountNotFoundError,
    ExchangeUnavailableError,
    WorkerUnavailableError,
)
from autotrading.application.accounts.read_exchange_state import ReadExchangeStateCommand, ReadExchangeStateUseCase
from autotrading.application.flows.errors import FlowAccountNotFoundError, FlowExchangeUnavailableError
from autotrading.domain.accounts.account_id import AccountId
from autotrading.domain.accounts.account_state import AccountState
from autotrading.domain.accounts.balance import Balance
from autotrading.domain.accounts.position import Position


class FakeAccountStateAdapter:
    """The worker reached in process instead of over HTTP: the same use case the worker runs, for the same tenant."""

    def __init__(self, worker: Callable[[], ReadExchangeStateUseCase]) -> None:
        self._worker = worker
        self.reachable = True

    def read_state(self, account_id: AccountId) -> AccountState:
        if not self.reachable:
            raise WorkerUnavailableError
        return self._worker().execute(ReadExchangeStateCommand(account_id))

    def open_positions_of(self, account_id: UUID) -> tuple[str, ...]:
        return tuple(position.coin for position in self._state_for_flows(account_id).positions)

    def _state_for_flows(self, account_id: UUID) -> AccountState:
        try:
            return self.read_state(AccountId(account_id))
        except AccountNotFoundError as error:
            raise FlowAccountNotFoundError from error
        except (ExchangeUnavailableError, WorkerUnavailableError) as error:
            raise FlowExchangeUnavailableError from error


class InMemoryAccountStateAdapter:
    """The state of the accounts of a test given as it is: the positions they all hold open."""

    def __init__(self, *positions: Position) -> None:
        self.positions = positions
        self.reachable = True

    def read_state(self, account_id: AccountId) -> AccountState:  # noqa: ARG002 - the same for every account
        if not self.reachable:
            raise WorkerUnavailableError
        usdc = Balance(Decimal(1000), "USDC")
        return AccountState(usdc, usdc, self.positions, datetime(2026, 12, 30, tzinfo=UTC))
