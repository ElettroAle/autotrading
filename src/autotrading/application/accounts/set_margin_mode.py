from dataclasses import dataclass

from autotrading.application.accounts.errors import MarginModeChangeWithOpenActivityError
from autotrading.application.accounts.get_account import find_account
from autotrading.application.accounts.ports import AccountRepositoryPort, AccountStatePort, AccountWaitingOrdersPort
from autotrading.domain.accounts.account_id import AccountId
from autotrading.domain.margin_mode import MarginMode


@dataclass(frozen=True, slots=True)
class SetMarginModeCommand:
    account_id: AccountId
    margin_mode: MarginMode


class SetMarginModeUseCase:
    """Chooses whether the positions of an account are guaranteed each by its own margin or in common by the balance of
    the account (R6.3.6, ADR margine-isolato-o-in-comune-scelto-per-conto).

    The choice changes only while the account has no open position, read now on its exchange, and no order waiting: the
    margin of what is already there is never changed. The openings that follow use it.
    """

    def __init__(
        self, accounts: AccountRepositoryPort, state: AccountStatePort, waiting: AccountWaitingOrdersPort
    ) -> None:
        self._accounts = accounts
        self._state = state
        self._waiting = waiting

    def execute(self, command: SetMarginModeCommand) -> None:
        account = find_account(self._accounts, command.account_id)
        if account.margin_mode is command.margin_mode:
            return
        self._require_nothing_open(command.account_id)
        self._accounts.replace(account.with_margin_mode(command.margin_mode))

    def _require_nothing_open(self, account_id: AccountId) -> None:
        if self._waiting.has_waiting_orders(account_id) or self._state.read_state(account_id).positions:
            raise MarginModeChangeWithOpenActivityError
