"""The steps of the trials of the flows on the past (R4.2.1-R4.2.3): the API through the use cases of the tenant, the
worker through the queue it runs, the MCP server through the client of the SDK.
"""

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import cast

import pytest
from pytest_bdd import given, parsers, then, when

from autotrading.application.agent.register_provider_key import RegisterProviderKeyCommand
from autotrading.application.flows.create_flow import AssetUniverseRequest
from autotrading.application.flows.duplicate_flow import DuplicateFlowCommand
from autotrading.application.flows.errors import TrialNotConfirmedError, TrialNotFoundError
from autotrading.application.flows.list_trials import ListedTrial
from autotrading.application.flows.read_trial import ReadTrialCommand, TrialView
from autotrading.application.flows.request_trial import RequestTrialCommand
from autotrading.domain.errors import AutotradingError
from autotrading.domain.flows.closed_position import ClosedPosition, CloseReason
from autotrading.domain.flows.errors import TrialStrategyNotClassicError
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.trial import Trial, TrialChanges, TrialStatus
from autotrading.domain.flows.trial_results import TrialCycle
from tests.fakes.trial_market_history import candle
from tests.support.classic_strategy_steps import SIX_ASSETS, classic_command
from tests.support.flow_steps import KEY, valid_command
from tests.support.json_values import json_objects
from tests.support.mcp_session import McpSession, body_of
from tests.support.provider_key import key_values
from tests.support.steps import quoted
from tests.support.trials import FIRST_OCTOBER, PARAMETERS, THIRD_OCTOBER, Trials, ignore_step

HOUR = timedelta(hours=1)
# One long of the strongest asset, none short: with flat prices the strongest is the first by name, BTC.
LONG_ONLY = {**PARAMETERS, "deboli": "0", "quota": "10", "leva": "3", "stop_loss": "1.765", "take_profit": None}
TRIAL_TOOLS = (
    "estimate_flow_trial",
    "start_flow_trial",
    "list_trials",
    "read_trial",
    "list_trial_cycles",
    "cancel_trial",
    "delete_trial",
)


@dataclass
class TrialScenario:
    trials: Trials = field(default_factory=Trials)
    flow: str = "alfa"
    asked: list[Trial] = field(default_factory=list)
    estimate_cycles: int = 0
    estimate_cost: Decimal | None = None
    error: AutotradingError | None = None
    view: TrialView | None = None
    listed: tuple[ListedTrial, ...] = ()
    seen_while_running: list[str] = field(default_factory=list)
    refusals: list[int] = field(default_factory=list)
    tool_answers: list[dict[str, object]] = field(default_factory=list)
    before: tuple[object, ...] = ()
    # The virtual capital the trial asks, the one of the flow unless a step names it.
    capital: Decimal | None = None

    @property
    def shown(self) -> TrialView:
        assert self.view is not None
        return self.view

    def run(self, **plan: object) -> None:
        self.view = self.trials.tried(plan=self.trials.plan(flow=self.flow, **plan))  # type: ignore[arg-type]  # the fields of a plan

    def cycles(self) -> tuple[TrialCycle, ...]:
        return self.trials.cycles(self.shown.trial.id.value)

    def refused(self) -> str:
        assert self.error is not None
        return str(self.error)

    def ask_estimate(self, **plan: object) -> None:
        command = self.trials.plan(flow=self.flow, **plan)  # type: ignore[arg-type]  # the fields of a plan
        try:
            estimate = self.trials.platform.use_cases_of("anna").estimate_trial.execute(command)
        except AutotradingError as error:
            self.error = error
            return
        self.estimate_cycles, self.estimate_cost = estimate.trial.cycles_total, estimate.model_cost_usd

    def state_of_the_platform(self) -> tuple[object, ...]:
        platform = self.trials.platform
        tenant = platform.tenant_of("anna")
        return (
            tuple(flow for flow in platform.flows.of(tenant)),
            len(platform.cycles.records) if hasattr(platform.cycles, "records") else 0,
            len(platform.order_exchange.sent),
        )


@pytest.fixture
def story() -> TrialScenario:
    return TrialScenario()


@given(parsers.re(r'^che "(?P<user>[^"]+)" ha il flusso "(?P<flow>[^"]+)" alla versione 3 .+ 60 minuti$'))
def flow_at_version_3(story: TrialScenario, user: str, flow: str) -> None:
    saved = story.trials.add_flow(user, flow, versions=3)
    assert saved.configuration.version == 3


# The API.


@when('"anna" chiede la stima di una prova dal 1 al 3 ottobre 2026')
def estimate_two_days(story: TrialScenario) -> None:
    story.ask_estimate(since=FIRST_OCTOBER, until=THIRD_OCTOBER)


@then("la stima è di 48 cicli senza costo di modello")
def estimated(story: TrialScenario) -> None:
    assert (story.estimate_cycles, story.estimate_cost) == (48, Decimal(0))


@then("nessuna prova è stata avviata")
def nothing_started(story: TrialScenario) -> None:
    assert story.trials.platform.use_cases_of("anna").list_trials.execute() == ()


@when('"anna" chiede la prova senza confermarla')
def request_without_confirmation(story: TrialScenario) -> None:
    command = RequestTrialCommand(story.trials.plan(), confirmed=False)
    with pytest.raises(TrialNotConfirmedError) as refusal:
        story.trials.platform.use_cases_of("anna").request_trial.execute(command)
    story.error = refusal.value


@then("la richiesta è rifiutata perché manca la conferma")
def refused_without_confirmation(story: TrialScenario) -> None:
    assert "conferma" in story.refused()
    nothing_started(story)


@when('"anna" chiede la prova confermandola')
def request_confirmed(story: TrialScenario) -> None:
    story.asked.append(story.trials.request())


@then(parsers.re(r'^la prova è "(?P<status>in coda|conclusa|annullata|fallita)"$'))
def trial_status(story: TrialScenario, status: str) -> None:
    trial = story.view.trial if story.view is not None else story.asked[-1]
    assert trial.status.value == status, trial.failure


@given(quoted('che "anna" ha la bozza "{draft}" del flusso'))
def a_draft(story: TrialScenario, draft: str) -> None:
    command = DuplicateFlowCommand(story.trials.flow("anna", "alfa").id)
    copy = story.trials.platform.use_cases_of("anna").duplicate_flow.execute(command)
    assert copy.name.value == draft
    story.flow = draft


@when('"anna" prova la bozza sugli asset "BTC" e "ETH"')
def try_the_draft(story: TrialScenario) -> None:
    story.run(changes=TrialChanges(assets=("BTC", "ETH")))


@then("nessun ordine è arrivato all'exchange")
def no_order_on_the_exchange(story: TrialScenario) -> None:
    assert story.trials.platform.order_exchange.sent == []


@given(parsers.re(r'^che "anna" ha il flusso "beta" con 5 forti su 6 asset$'))
def flow_with_five_strong(story: TrialScenario) -> None:
    parameters = {**PARAMETERS, "forti": "5", "deboli": "0"}
    story.trials.add_flow("anna", "beta", assets=SIX_ASSETS, parameters=parameters)
    story.flow = "beta"


@when('"anna" prova "beta" con 4 forti')
def try_with_four_strong(story: TrialScenario) -> None:
    story.trials.history.prices.update(dict.fromkeys(SIX_ASSETS, Decimal(100)))
    story.before = (story.trials.flow("anna", "beta"),)
    story.run(changes=TrialChanges(parameters={"forti": "4"}))


@then("la prova usa 4 forti")
def four_strong(story: TrialScenario) -> None:
    first = story.cycles()[0]
    assert [decision.action.value for decision in first.decisions].count("apri") == 4


@then('il flusso "beta" ha ancora 5 forti alla stessa versione')
def flow_unchanged(story: TrialScenario) -> None:
    flow = story.trials.flow("anna", "beta")
    assert (flow,) == story.before
    setup = flow.configuration.assigned_classic_strategy
    assert setup is not None
    assert setup.values["forti"] == 5


@given('che "anna" ha una prova conclusa')
def a_completed_trial(story: TrialScenario) -> None:
    story.run()


@when('"anna" la cancella')
def delete_it(story: TrialScenario) -> None:
    story.trials.platform.use_cases_of("anna").delete_trial.execute(story.shown.trial.id.value)


@then("la prova e i suoi cicli non esistono più")
def gone(story: TrialScenario) -> None:
    use_cases = story.trials.platform.use_cases_of("anna")
    assert use_cases.list_trials.execute() == ()
    with pytest.raises(TrialNotFoundError):
        story.cycles()


@when('"bruno" chiede le prove')
def bruno_lists(story: TrialScenario) -> None:
    story.listed = story.trials.platform.use_cases_of("bruno").list_trials.execute()


@then("non ne vede nessuna")
def bruno_sees_none(story: TrialScenario) -> None:
    assert story.listed == ()


@then('"bruno" non può leggere, annullare né cancellare la prova di "anna"')
def bruno_cannot(story: TrialScenario) -> None:
    use_cases = story.trials.platform.use_cases_of("bruno")
    trial_id = story.shown.trial.id.value
    with pytest.raises(TrialNotFoundError):
        use_cases.read_trial.execute(ReadTrialCommand(trial_id))
    for attempt in (use_cases.cancel_trial, use_cases.delete_trial):
        with pytest.raises(TrialNotFoundError):
            attempt.execute(trial_id)
    assert story.trials.read(trial_id).trial.status is TrialStatus.COMPLETED


@given(quoted('che "anna" ha il flusso discrezionale "{flow}"'))
def discretionary_flow(story: TrialScenario, flow: str) -> None:
    use_cases = story.trials.platform.use_cases_of("anna")
    use_cases.register_provider_key.execute(RegisterProviderKeyCommand("OpenRouter", key_values(KEY)))
    use_cases.create_flow.execute(valid_command(story.trials.platform, "anna", flow))
    story.flow = flow


@when(quoted('"anna" chiede la stima di una prova di "{flow}"'))
def estimate_of(story: TrialScenario, flow: str) -> None:
    story.flow = flow
    story.ask_estimate()


@then("la richiesta è rifiutata perché la prova vale solo per le strategie classiche")
def refused_discretionary(story: TrialScenario) -> None:
    assert isinstance(story.error, TrialStrategyNotClassicError)


@when('"anna" chiede la stima di una prova che finisce nel futuro')
def estimate_the_future(story: TrialScenario) -> None:
    story.ask_estimate(until=story.trials.now + HOUR)


@when('"anna" chiede la stima di una prova di 181 giorni')
def estimate_181_days(story: TrialScenario) -> None:
    story.ask_estimate(since=story.trials.now - timedelta(days=181), until=story.trials.now)


@then(quoted('la richiesta è rifiutata con "{reason}"'))
def refused_with(story: TrialScenario, reason: str) -> None:
    assert story.refused() == reason


@given('che "anna" ha il flusso "breve" con l\'intervallo di 30 minuti')
def short_interval(story: TrialScenario) -> None:
    story.trials.add_flow("anna", "breve", cycle_minutes=30)


@then("la richiesta è rifiutata con un motivo che nomina i 60 minuti")
def refused_for_the_interval(story: TrialScenario) -> None:
    assert "60 minuti" in story.refused()


# The worker.


@given('che "anna" ha chiesto due prove')
def two_trials(story: TrialScenario) -> None:
    story.asked.extend((story.trials.request(), story.trials.request()))


@when("il worker esegue la coda")
def run_the_queue(story: TrialScenario) -> None:
    def observe(running: Trial) -> None:
        if not story.asked:
            return
        other = story.trials.read(story.asked[-1].id.value).trial
        if other.id != running.id:
            story.seen_while_running.append(other.status.value)

    story.trials.on_step = observe
    story.trials.run_queue()


@then('mentre la prima era in esecuzione la seconda era "in coda"')
def second_waited(story: TrialScenario) -> None:
    assert set(story.seen_while_running) == {"in coda"}


@then("la seconda parte dopo la fine della prima")
def second_runs_next(story: TrialScenario) -> None:
    first, second = (story.trials.read(trial.id.value).trial for trial in story.asked)
    assert (first.status, second.status) == (TrialStatus.COMPLETED, TrialStatus.QUEUED)
    story.trials.on_step = ignore_step
    story.trials.run_queue()
    assert story.trials.read(second.id.value).trial.status is TrialStatus.COMPLETED


@given('che "anna" ha una prova in esecuzione')
def a_running_trial(story: TrialScenario) -> None:
    story.asked.append(story.trials.request())


@when('"anna" la annulla dopo 3 cicli')
def cancel_after_three(story: TrialScenario) -> None:
    def cancel(trial: Trial) -> None:
        if trial.cycles_done == 3:
            story.trials.platform.use_cases_of("anna").cancel_trial.execute(trial.id.value)

    story.trials.on_step = cancel
    story.trials.run_queue()
    story.view = story.trials.read(story.asked[-1].id.value)


@then("conserva i 3 cicli già simulati")
def keeps_three(story: TrialScenario) -> None:
    assert (len(story.cycles()), story.shown.trial.cycles_done, len(story.shown.results.equity)) == (3, 3, 3)


@given('che il worker si è fermato durante la prova di "anna"')
def stopped_worker(story: TrialScenario) -> None:
    story.asked.append(story.trials.request())

    def stop(trial: Trial) -> None:
        if trial.cycles_done == 2:
            raise _WorkerStoppedError

    story.trials.on_step = stop
    with pytest.raises(_WorkerStoppedError):
        story.trials.run_queue()
    assert story.trials.read(story.asked[-1].id.value).trial.status is TrialStatus.RUNNING


class _WorkerStoppedError(Exception):
    """The process of the worker ends in the middle of a trial."""


@when("il worker riparte")
def restart(story: TrialScenario) -> None:
    story.trials.on_step = ignore_step
    story.trials.restart_worker()


@then('la prova torna "in coda" senza cicli')
def back_in_the_queue(story: TrialScenario) -> None:
    view = story.trials.read(story.asked[-1].id.value)
    assert (view.trial.status, view.trial.cycles_done, view.results.equity) == (TrialStatus.QUEUED, 0, ())


@then('rieseguita è "conclusa" con 48 cicli')
def completed_again(story: TrialScenario) -> None:
    story.trials.run_queue()
    trial = story.trials.read(story.asked[-1].id.value).trial
    assert (trial.status, trial.cycles_done) == (TrialStatus.COMPLETED, 48)


@given('che il mercato di "BTC" sale e quello di "ETH" scende')
def trending_market(story: TrialScenario) -> None:
    story.trials.history.drift.update(BTC=Decimal(5), ETH=Decimal("-0.5"))


@when('il worker esegue la prova di "anna"')
def run_the_trial(story: TrialScenario) -> None:
    story.before = story.state_of_the_platform()
    story.run(capital=story.capital)


@then('la prova è "conclusa" all\'avanzamento di 48 cicli su 48')
def completed(story: TrialScenario) -> None:
    trial = story.shown.trial
    assert (trial.status, trial.cycles_done, trial.cycles_total) == (TrialStatus.COMPLETED, 48, 48)


@then("riporta l'equity nel tempo accanto al solo detenere BTC")
def equity_beside_btc(story: TrialScenario) -> None:
    equity = story.shown.results.equity
    assert (len(equity), equity[0].snapshot.planned_at, equity[-1].snapshot.planned_at) == (
        49,
        FIRST_OCTOBER,
        THIRD_OCTOBER,
    )
    assert equity[-1].btc_value is not None
    assert equity[0].btc_value is not None
    assert equity[-1].btc_value > equity[0].btc_value


@then("riporta rendimento, drawdown peggiore, operazioni, percentuale vinte, commissioni e funding")
def statistics(story: TrialScenario) -> None:
    figures = story.shown.statistics
    assert figures is not None
    assert figures.return_percent is not None
    assert figures.return_percent > 0
    assert figures.btc_return_percent is not None
    assert figures.total_fees > 0
    assert (figures.max_drawdown_percent >= 0, figures.funding, figures.operations.operations) == (True, Decimal(0), 0)
    assert figures.operations.win_rate_percent is None


@then("ogni ciclo riporta le decisioni con il motivo della strategia")
def decisions_with_reasons(story: TrialScenario) -> None:
    cycles = story.cycles()
    assert len(cycles) == 48
    assert all(decision.reasoning.startswith("posto ") for cycle in cycles for decision in cycle.decisions)
    assert [decision.action.value for decision in cycles[0].decisions] == ["apri", "apri"]


@then('il flusso "alfa", i suoi cicli e il conto non sono cambiati')
def nothing_written(story: TrialScenario) -> None:
    assert story.state_of_the_platform() == story.before


@given("che lo storico del mercato non risponde")
def market_down(story: TrialScenario) -> None:
    story.trials.history.unavailable = True


@then('la prova è "fallita" con il motivo')
def failed_with_reason(story: TrialScenario) -> None:
    trial = story.shown.trial
    assert trial.status is TrialStatus.FAILED
    assert trial.failure is not None
    assert "storico del mercato non disponibile" in trial.failure


@given('che la candela di "ETH" aperta alle 10:00 sale del 50%')
def jump_at_ten(story: TrialScenario) -> None:
    ten = FIRST_OCTOBER + 10 * HOUR
    story.trials.history.named["ETH", ten] = candle(ten, "3000", close="4500")


@when('il worker esegue la prova di "anna" dalle 09:00 alle 12:00')
def run_around_ten(story: TrialScenario) -> None:
    story.run(since=FIRST_OCTOBER + 9 * HOUR, until=FIRST_OCTOBER + 12 * HOUR)


@then(parsers.re(r'^il ciclo delle (?P<hour>\d+):00 mette "(?P<asset>[^"]+)" al primo posto$'))
def first_of_the_ranking(story: TrialScenario, hour: str, asset: str) -> None:
    [cycle] = [cycle for cycle in story.cycles() if cycle.planned_at.hour == int(hour)]
    [first] = [decision for decision in cycle.decisions if decision.reasoning.startswith("posto 1 ")]
    assert first.asset == asset


@given('che "anna" ha il flusso "universo" con l\'universo automatico di 2 asset')
def universe_flow(story: TrialScenario) -> None:
    platform = story.trials.platform
    command = classic_command(platform, "anna", "universo", {**PARAMETERS}, assets=())
    command = replace(command, cycle_minutes=60, asset_universe=AssetUniverseRequest(True, 2, 7, 1))
    platform.use_cases_of("anna").create_flow.execute(command)
    story.flow = "universo"
    story.trials.history.prices.update(SOL=Decimal(150))


@given('che i volumi di "SOL" superano gli altri dal 4 ottobre 2026')
def volumes_of_sol(story: TrialScenario) -> None:
    story.trials.history.volumes["SOL"] = (datetime(2026, 10, 4, tzinfo=UTC), Decimal(10_000_000))


@when('il worker esegue la prova di "universo" dal 3 al 7 ottobre 2026')
def run_the_universe(story: TrialScenario) -> None:
    story.run(since=datetime(2026, 10, 3, tzinfo=UTC), until=datetime(2026, 10, 7, tzinfo=UTC))


@then('"SOL" entra nella prova con il ciclo di lunedì 5 ottobre')
def sol_enters_on_monday(story: TrialScenario) -> None:
    decided = {
        cycle.planned_at: {decision.asset for decision in cycle.decisions}
        for page in (1, 2)
        for cycle in story.trials.cycles(story.shown.trial.id.value, page=page)
    }
    monday = datetime(2026, 10, 5, tzinfo=UTC)
    assert "SOL" not in decided[monday - HOUR]
    assert "SOL" in decided[monday]


@then("la prova dichiara che mancano gli asset non più quotati")
def declares_the_missing_assets(story: TrialScenario) -> None:
    assert any("non più quotati" in note for note in story.shown.trial.notes)


# The simulated execution (R4.2.3).


def _long_only(story: TrialScenario, capital: str = "2000", **changes: str | None) -> None:
    story.trials.add_flow("anna", "lungo", parameters={**LONG_ONLY, **changes})
    story.flow = "lungo"
    story.capital = Decimal(capital)


@given('che "anna" ha una strategia che apre long 0,01 "BTC" e la candela successiva apre a 60000')
def opens_a_hundredth(story: TrialScenario) -> None:
    _long_only(story)


def _first(story: TrialScenario) -> ClosedPosition:
    return story.shown.results.positions[0]


@then("la posizione è aperta a 60060")
def opened_at_60060(story: TrialScenario) -> None:
    [execution] = json_objects(cast("dict[str, object]", story.cycles()[0].documents["order_execution"])["risultato"])
    assert (execution["size"], Decimal(str(execution["price"]))) == ("0.01000", Decimal(60060))


@then("la commissione è tolta dal capitale virtuale")
def fee_taken(story: TrialScenario) -> None:
    first = story.shown.results.equity[0].snapshot
    assert first.fees == Decimal("0.01") * Decimal(60060) * Decimal("0.00045")
    assert first.equity == Decimal(2000) - first.fees + first.unrealized_pnl


@given("che il capitale virtuale non raggiunge l'ordine minimo")
def capital_too_small(story: TrialScenario) -> None:
    _long_only(story, "20")


@then("l'ordine non è eseguito")
def nothing_executed(story: TrialScenario) -> None:
    assert story.shown.results.positions == ()
    assert all(point.snapshot.fees == 0 for point in story.shown.results.equity)


@then("il ciclo riporta il motivo")
def cycle_with_reason(story: TrialScenario) -> None:
    assert "minimo" in str(story.cycles()[0].documents)


@given('che "anna" ha una posizione di prova con stop a 59000')
def with_stop(story: TrialScenario) -> None:
    _long_only(story)


@given('che "anna" ha una posizione di prova con stop a 59000 e take profit a 61000')
def with_stop_and_target(story: TrialScenario) -> None:
    _long_only(story, take_profit="1.565")


@given("che la candela successiva scende a 58900")
def next_candle_falls(story: TrialScenario) -> None:
    at = FIRST_OCTOBER + HOUR
    story.trials.history.named["BTC", at] = candle(at, "60000", low="58900")


@given("che la candela successiva scende a 58900 e sale a 61100")
def next_candle_both(story: TrialScenario) -> None:
    at = FIRST_OCTOBER + HOUR
    story.trials.history.named["BTC", at] = candle(at, "60000", low="58900", high="61100")


@then('la posizione è chiusa a 59000 meno lo slippage con motivo "stop loss"')
def closed_at_the_stop(story: TrialScenario) -> None:
    closed = _first(story)
    assert (closed.closing.price, closed.reason) == (Decimal(58941), CloseReason.STOP_LOSS)
    assert closed.closing.at == FIRST_OCTOBER + 2 * HOUR


@given('che "anna" ha una posizione di prova tenuta per tutto il periodo con un funding orario')
def held_with_funding(story: TrialScenario) -> None:
    _long_only(story, stop_loss="25")
    story.trials.history.rates["BTC"] = Decimal("0.0001")


@then("la posizione paga il funding di ogni ora del periodo")
def funding_paid(story: TrialScenario) -> None:
    figures = story.shown.statistics
    assert figures is not None
    # 0.01 at 60000 and 0.01% an hour, for the 48 hours of the period.
    assert figures.funding == Decimal("-2.88")


# The MCP server.


def _mcp(story: TrialScenario) -> McpSession:
    return McpSession(story.trials.platform)


def _answer(story: TrialScenario, tool: str, **arguments: object) -> dict[str, object]:
    result = _mcp(story).call_as("anna", tool, arguments)
    answer = body_of(result)
    story.tool_answers.append(answer)
    return answer


def _period(story: TrialScenario, until: datetime = THIRD_OCTOBER) -> dict[str, object]:
    flow: Flow = story.trials.flow("anna", story.flow)
    return {"flow_id": str(flow.id.value), "since": FIRST_OCTOBER.isoformat(), "until": until.isoformat()}


@when('"anna" stima e avvia con conferma una prova con gli strumenti MCP')
def start_with_tools(story: TrialScenario) -> None:
    assert _answer(story, "estimate_flow_trial", **_period(story))["cycles"] == 48
    started = _answer(story, "start_flow_trial", **_period(story), confirmed=True)
    assert started["status"] == "in coda"


@then('con gli strumenti MCP "anna" elenca la prova "conclusa" e ne legge risultati e cicli')
def read_with_tools(story: TrialScenario) -> None:
    [listed] = json_objects(_answer(story, "list_trials")["trials"])
    assert listed["status"] == "conclusa"
    detail = _answer(story, "read_trial", trial_id=listed["id"])
    assert len(json_objects(detail["equity"])) == 49
    assert cast("dict[str, object]", detail["statistics"])["return_percent"] is not None
    cycles = json_objects(_answer(story, "list_trial_cycles", trial_id=listed["id"])["cycles"])
    assert len(cycles) == 48


def _trial_id(story: TrialScenario) -> object:
    [listed] = json_objects(_answer(story, "list_trials")["trials"])
    return listed["id"]


@when('"anna" chiede con gli strumenti MCP di annullarla')
def cancel_with_tools(story: TrialScenario) -> None:
    _answer(story, "cancel_trial", trial_id=_trial_id(story))


@then("lo strumento risponde che la prova è conclusa")
def cannot_cancel(story: TrialScenario) -> None:
    refusal = story.tool_answers[-1]
    assert refusal["status"] == 409
    assert "conclusa" in str(refusal["detail"])


@when('"anna" la cancella con gli strumenti MCP')
def delete_with_tools(story: TrialScenario) -> None:
    trial_id = _trial_id(story)
    assert _answer(story, "delete_trial", trial_id=trial_id) == {"deleted": trial_id}


@then("l'elenco delle prove è vuoto")
def empty_list(story: TrialScenario) -> None:
    assert _answer(story, "list_trials")["trials"] == []


@when('"anna" chiede con gli strumenti MCP la stima di una prova che finisce nel futuro')
def future_with_tools(story: TrialScenario) -> None:
    _answer(story, "estimate_flow_trial", **_period(story, story.trials.now + HOUR))


@then(quoted('lo strumento risponde "{reason}"'))
def tool_says(story: TrialScenario, reason: str) -> None:
    assert story.tool_answers[-1]["detail"] == reason


@then(quoted('con gli strumenti MCP "anna" legge la posizione chiusa con motivo "{reason}"'))
def position_with_tools(story: TrialScenario, reason: str) -> None:
    detail = _answer(story, "read_trial", trial_id=str(story.shown.trial.id.value))
    assert json_objects(detail["positions"])[0]["reason"] == reason


@when("un client senza accesso chiede gli strumenti delle prove")
def without_access(story: TrialScenario) -> None:
    session = _mcp(story)
    for number, tool in enumerate(TRIAL_TOOLS):
        call = {"jsonrpc": "2.0", "id": number, "method": "tools/call", "params": {"name": tool, "arguments": {}}}
        story.refusals.append(session.post("/mcp", call).status_code)


@then("la richiesta è rifiutata")
def refused_without_access(story: TrialScenario) -> None:
    assert story.refusals == [401] * len(TRIAL_TOOLS)
