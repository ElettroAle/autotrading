"""R6.3.6: the choice of the margin of an account as the API takes it, on the use cases of a tenant built on the fake
adapters (ADR margine-isolato-o-in-comune-scelto-per-conto).
"""

from dataclasses import dataclass
from decimal import Decimal

import pytest
from pytest_bdd import given, scenarios, then, when

from autotrading.application.accounts.errors import AccountNotFoundError, MarginModeChangeWithOpenActivityError
from autotrading.application.errors import ApplicationError
from autotrading.domain.accounts.account import Account
from autotrading.domain.margin_mode import MarginMode
from tests.support.margin_mode_steps import chooses_margin
from tests.support.platform import Platform
from tests.support.simulated_exchange_steps import open_long, register_simulated, simulated_account_of

scenarios(
    "E6-piattaforma-e-operativita/F6.3-strumenti-di-prova/R6.3.6-margine-in-comune-tra-le-posizioni-di-un-conto/api/R6.3.6-margine-in-comune-tra-le-posizioni-di-un-conto.feature"
)

OWNER = "anna"


@dataclass
class Choice:
    """Who asked to change the margin of the account of anna, and why the request was refused."""

    before: MarginMode = MarginMode.ISOLATED
    refusal: ApplicationError | None = None


@pytest.fixture
def platform() -> Platform:
    platform = Platform()
    platform.offers_simulated_exchange()
    return platform


@pytest.fixture
def choice() -> Choice:
    return Choice()


def account(platform: Platform) -> Account:
    return simulated_account_of(platform, OWNER)


def asks_common_margin(platform: Platform, choice: Choice, user: str) -> None:
    try:
        chooses_margin(platform, user, account(platform), MarginMode.CROSS)
    except (MarginModeChangeWithOpenActivityError, AccountNotFoundError) as error:
        choice.refusal = error


@given("un conto con una posizione aperta")
def account_with_a_position(platform: Platform) -> None:
    register_simulated(platform, OWNER, Decimal(1000))
    open_long(platform, OWNER)


@given("un conto di un altro utente")
def account_of_another_user(platform: Platform) -> None:
    register_simulated(platform, OWNER, Decimal(1000))


@when("l'utente cambia il margine del conto")
def user_changes_the_margin(platform: Platform, choice: Choice) -> None:
    asks_common_margin(platform, choice, OWNER)


@when("l'utente ne cambia il margine")
def another_user_changes_the_margin(platform: Platform, choice: Choice) -> None:
    asks_common_margin(platform, choice, "bruno")


@then("la richiesta è rifiutata con il motivo")
def refused_with_the_reason(choice: Choice) -> None:
    assert isinstance(choice.refusal, MarginModeChangeWithOpenActivityError)
    assert str(choice.refusal) == "il margine si cambia solo senza posizioni aperte né ordini in attesa"


@then("il margine del conto resta quello di prima")
def margin_unchanged(platform: Platform, choice: Choice) -> None:
    assert account(platform).margin_mode is choice.before


@then("la richiesta è rifiutata come conto inesistente")
def refused_as_unknown(platform: Platform, choice: Choice) -> None:
    assert isinstance(choice.refusal, AccountNotFoundError)
    assert account(platform).margin_mode is choice.before
