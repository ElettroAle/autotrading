"""R6.3.5: the simulated account pays and receives the funding of its positions at every turn of the hour, with the real
rate of the hour (ADR funding-orario-del-conto-simulato-dai-tassi-reali). The flow "alfa" sends its orders through the
use case the cycle sends them with; the real rates are those the fake reading of the real market published, and a round
of the worker pays them before it settles the positions. Reading the account is what the worker does at every cycle
and at the periodic check: the round of the simulated exchange, then the ledger of the account from what is new.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.application.flows.record_account_executions import RecordAccountExecutionsCommand
from autotrading.application.orders.execute_flow_orders import ExecuteFlowOrdersCommand
from autotrading.domain.accounts.account import Account
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.ledger import FundingPayment
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_order import FlowClosing, FlowOpening, FlowOrder
from autotrading.domain.orders.funding_rate import HourlyFundingRate
from autotrading.domain.orders.protection_request import ProtectionRequest
from tests.support.flows import a_configuration, a_flow
from tests.support.platform import Platform
from tests.support.simulated_exchange_steps import *  # noqa: F403 - the steps of the simulated exchange, shared by the features
from tests.support.simulated_exchange_steps import book_of, simulated_account_of
from tests.support.simulated_trading_steps import flow_orders, settles

scenarios(
    "E6-piattaforma-e-operativita/F6.3-strumenti-di-prova/R6.3.5-funding-sul-conto-simulato/worker/R6.3.5-funding-sul-conto-simulato.feature"
)

# The positions open at twenty past ten; the round of a turn of the hour runs half a minute after it.
OPENED_AT = datetime(2026, 12, 13, 10, 20, tzinfo=UTC)
HOUR = timedelta(hours=1)
ROUND_DELAY = timedelta(seconds=30)
# What the real market publishes for an hour no scenario names the rate of.
DEFAULT_RATE = Decimal("0.0001")
# Three hours, each with a rate of its own.
THREE_RATES = (Decimal("0.0001"), Decimal("0.0002"), Decimal("-0.00005"))
DEFAULT_STOP_PERCENT = Decimal(5)
AMOUNT = r"-?[\d,]+"


def amount(text: str) -> Decimal:
    return Decimal(text.replace(",", "."))


@dataclass
class Funding:
    """The flow "alfa" on the simulated account of anna, the turns of the hour a scenario looks at with their rates,
    and the balance before them.
    """

    platform: Platform
    flow: Flow | None = None
    rate: Decimal = DEFAULT_RATE
    turns: list[tuple[datetime, Decimal]] = field(default_factory=list)
    balance_before: Decimal = Decimal(0)

    @property
    def account(self) -> Account:
        return simulated_account_of(self.platform, "anna")

    @property
    def alfa(self) -> Flow:
        assert self.flow is not None, "the flow alfa holds nothing"
        return self.flow

    @property
    def now(self) -> datetime:
        return self.platform.offers_simulated_exchange().now

    @property
    def balance(self) -> Decimal:
        return book_of(self.platform, "anna").account.balance

    @property
    def hour(self) -> datetime:
        assert self.turns, "no hour turned"
        return self.turns[-1][0]

    def holds(self, direction: Direction, value: Decimal) -> None:
        protection = ProtectionRequest(None, None, DEFAULT_STOP_PERCENT, None)
        self.sends(FlowOpening("BTC", direction, value, 1, protection))
        [position] = book_of(self.platform, "anna").account.positions
        assert (position.direction, position.size * self.platform.order_exchange.markets["BTC"].mid_price) == (
            direction,
            value,
        )

    def sends(self, order: FlowOrder) -> None:
        account = self.account
        command = ExecuteFlowOrdersCommand(account.id.value, self.alfa.id.value, self.now, (order,))
        flow_orders(self.platform, account.tenant_id).execute(command)
        self.reads_account()

    def turns_hour(self, rate: Decimal) -> None:
        """The next hour turns with its real rate published, and the round after it comes."""
        turn = self.now.replace(minute=0, second=0, microsecond=0) + HOUR
        self.platform.funding_rates.publish("BTC", turn, rate)
        self.turns.append((turn, rate))
        self.platform.offers_simulated_exchange().now = turn + ROUND_DELAY

    def reads_account(self) -> None:
        settles(self.platform)
        account = self.account
        record = self.platform.worker_for(account.tenant_id).record_account_executions
        record.execute(RecordAccountExecutionsCommand(account.id.value))

    def funding_of_alfa(self) -> list[FundingPayment]:
        entries = self.platform.ledger.funding.get(self.account.id.value, [])
        return [entry.payment for entry in entries if entry.flow_id == self.alfa.id]

    def owed(self, rate: Decimal) -> Decimal:
        """What the long of the flow pays at a rate, on its value at the real price."""
        [position] = book_of(self.platform, "anna").account.positions
        return position.funding(rate, self.platform.order_exchange.markets["BTC"].mid_price)

    def expected(self) -> list[FundingPayment]:
        return [FundingPayment("BTC", self.owed(rate), turn) for turn, rate in self.turns]


@pytest.fixture
def funding(platform: Platform) -> Funding:
    platform.offers_simulated_exchange().now = OPENED_AT
    return Funding(platform)


@given(parsers.re(r'che il flusso "alfa" tiene sul conto un long BTC del valore di (?P<value>\d+) USDC'))
def alfa_holds_long(funding: Funding, platform: Platform, value: str) -> None:
    account = funding.account
    flow = a_flow(
        account.tenant_id,
        name="alfa",
        status=FlowStatus.ACTIVE,
        account_id=account.id.value,
        configuration=a_configuration(assets=("BTC",)),
    )
    platform.flows.flows.append(flow)
    platform.flows.save_version(flow)
    funding.flow = flow
    funding.holds(Direction.LONG, Decimal(value))


@given(parsers.re(r'che il flusso "alfa" tiene invece uno short BTC del valore di (?P<value>\d+) USDC'))
def alfa_holds_short(funding: Funding, value: str) -> None:
    funding.sends(FlowClosing("BTC"))
    funding.holds(Direction.SHORT, Decimal(value))


@given(parsers.re(rf"che il tasso reale di funding di BTC per l'ora è (?P<rate>{AMOUNT})%"))
def real_rate_of_the_hour(funding: Funding, rate: str) -> None:
    funding.rate = amount(rate) / 100


@given('che il flusso "alfa" chiude il long BTC prima che scocchi l\'ora')
def alfa_closes_before_the_hour(funding: Funding) -> None:
    funding.sends(FlowClosing("BTC"))
    assert book_of(funding.platform, "anna").account.positions == ()


@given("che il conto non è stato letto per tre ore con il long BTC aperto")
def account_unread_for_three_hours(funding: Funding) -> None:
    funding.balance_before = funding.balance
    for rate in THREE_RATES:
        funding.turns_hour(rate)


@given("che i dati pubblici del mercato vero non rispondono quando il conto si legge")
def real_market_silent(funding: Funding, platform: Platform) -> None:
    """The hour turns while the rates cannot be read: the reading is tried, and nothing is paid."""
    funding.balance_before = funding.balance
    platform.funding_rates.unreadable.add("BTC")
    funding.turns_hour(DEFAULT_RATE)
    funding.reads_account()
    assert platform.funding_rates.readings[-1][0] == "BTC"
    assert funding.funding_of_alfa() == []
    assert funding.balance == funding.balance_before


@when("scocca l'ora")
def the_hour_turns(funding: Funding) -> None:
    funding.balance_before = funding.balance
    funding.turns_hour(funding.rate)
    funding.reads_account()


@when("il conto si legge di nuovo")
def account_read_again(funding: Funding) -> None:
    funding.reads_account()


@when("il conto si legge di nuovo dopo che rispondono")
def account_read_again_once_answering(funding: Funding, platform: Platform) -> None:
    """The real market answers again, and by then one more hour turned."""
    platform.funding_rates.unreadable.clear()
    funding.turns_hour(2 * DEFAULT_RATE)
    funding.reads_account()


@then(parsers.re(rf"il saldo virtuale scende di (?P<paid>{AMOUNT}) USDC"))
def balance_falls(funding: Funding, paid: str) -> None:
    assert funding.balance == funding.balance_before - amount(paid)


@then(parsers.re(rf"il saldo virtuale sale di (?P<received>{AMOUNT}) USDC"))
def balance_rises(funding: Funding, received: str) -> None:
    assert funding.balance == funding.balance_before + amount(received)


@then(
    parsers.re(
        rf'il registro delle operazioni di "alfa" ha un (?:pagamento|incasso) di funding di (?P<paid>{AMOUNT}) USDC '
        r"su BTC a quell'ora"
    )
)
def ledger_has_the_payment(funding: Funding, paid: str) -> None:
    assert funding.funding_of_alfa() == [FundingPayment("BTC", amount(paid), funding.hour)]


@then("il saldo virtuale non cambia per il funding")
def balance_unchanged(funding: Funding) -> None:
    assert funding.balance == funding.balance_before
    assert funding.platform.funding_rates.rates["BTC"] == [HourlyFundingRate(funding.hour, funding.rate)]


@then('il registro di "alfa" non ha un funding su BTC a quell\'ora')
def no_funding_that_hour(funding: Funding) -> None:
    assert [payment for payment in funding.funding_of_alfa() if payment.paid_at == funding.hour] == []


@then('il registro di "alfa" ha tre pagamenti di funding su BTC, uno per ora, ciascuno col tasso della sua ora')
def three_payments(funding: Funding) -> None:
    assert len(funding.turns) == len(THREE_RATES)
    assert funding.funding_of_alfa() == funding.expected()


@then("una seconda lettura subito dopo non aggiunge pagamenti")
def second_reading_adds_nothing(funding: Funding) -> None:
    funding.platform.offers_simulated_exchange().now += timedelta(seconds=5)
    funding.reads_account()
    assert funding.funding_of_alfa() == funding.expected()
    assert funding.balance == funding.balance_before + sum(payment.amount for payment in funding.expected())


@then("le ore rimaste da regolare sono regolate col loro tasso, nessuna persa e nessuna due volte")
def remaining_hours_settled_once(funding: Funding) -> None:
    assert funding.funding_of_alfa() == funding.expected()
    funding.reads_account()
    assert funding.funding_of_alfa() == funding.expected()
    assert funding.balance == funding.balance_before + sum(payment.amount for payment in funding.expected())
