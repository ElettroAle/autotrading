"""What the features of R6.3.6 share: the choice of the margin of an account as the dashboard sends it."""

from autotrading.application.accounts.set_margin_mode import SetMarginModeCommand
from autotrading.domain.accounts.account import Account
from autotrading.domain.margin_mode import MarginMode
from tests.support.platform import Platform


def chooses_margin(platform: Platform, user: str, account: Account, margin_mode: MarginMode) -> None:
    command = SetMarginModeCommand(account.id, margin_mode)
    platform.use_cases_of(user).set_margin_mode.execute(command)
