"""The steps of the trials of the flows that decide with a model, and of the cutoff of the models (R4.2.1, R4.2.2,
R4.2.5): the same platform of the trials, with the model, the recorded values and the past the test decides.
"""

import json
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from pytest_bdd import given, parsers, then, when

from autotrading.application.agent.errors import ModelKeyRejectedError
from autotrading.application.agent.register_provider_key import RegisterProviderKeyCommand
from autotrading.application.agent.remove_provider_key import RemoveProviderKeyCommand
from autotrading.application.flows.errors import FlowProviderKeyMissingError
from autotrading.application.flows.rank_flows import RankFlowsCommand
from autotrading.application.flows.set_model_cutoff import SetModelCutoffCommand
from autotrading.domain.agent.model_catalog import ModelCatalog
from autotrading.domain.agent.model_definition import ModelDefinition
from autotrading.domain.agent.model_usage import ModelPrices
from autotrading.domain.agent.provider_name import ProviderName
from autotrading.domain.flows.model_cutoff import NO_NOTICE, UNKNOWN_CUTOFF
from autotrading.domain.flows.trial import TrialStatus
from autotrading.domain.sources.news import NEWS
from autotrading.domain.sources.sentiment import SENTIMENT
from autotrading.domain.sources.sentiment_index import SentimentIndex
from autotrading.domain.sources.source_sample import CycleReference, SourceSample
from tests.fakes.trial_market_history import candle
from tests.support.flow_steps import KEY, valid_command
from tests.support.flows import OPENROUTER_MODEL, TEMPERATURE
from tests.support.json_values import json_objects
from tests.support.mcp_session import body_of
from tests.support.model_catalog import PLATFORM_MODELS
from tests.support.provider_key import key_values
from tests.support.source_selections import a_source_request
from tests.support.steps import quoted
from tests.support.trial_steps import TrialScenario, _mcp
from tests.support.trials import FIRST_OCTOBER, THIRD_OCTOBER

HOUR = timedelta(hours=1)
TEN = FIRST_OCTOBER + 10 * HOUR
PRICES = ModelPrices(Decimal("0.5"), Decimal("1.5"))
# 48 typical requests of 8000 input and 1000 output tokens at those prices.
EXPECTED_COST = Decimal("0.264")
JUNE = datetime(2026, 6, 1, tzinfo=UTC)
MARCH = datetime(2026, 3, 1, tzinfo=UTC)
RECORDED_NEWS = "notizia registrata dal ciclo vero"


def _catalog(story: TrialScenario, cutoff: date | None = None) -> None:
    definition = ModelDefinition(OPENROUTER_MODEL, (TEMPERATURE,), PRICES, cutoff)
    story.trials.platform.model_catalog = ModelCatalog((*PLATFORM_MODELS.models, definition))


def _discretionary(story: TrialScenario, name: str) -> None:
    _catalog(story)
    use_cases = story.trials.platform.use_cases_of("anna")
    use_cases.register_provider_key.execute(RegisterProviderKeyCommand("openrouter", key_values(KEY)))
    command = valid_command(story.trials.platform, "anna", name)
    sources = tuple(a_source_request(source) for source in ("indicatori", SENTIMENT.name, NEWS.name))
    use_cases.create_flow.execute(replace(command, sources=sources, cycle_minutes=60))
    story.flow = name
    story.trials.sentiment.indices = [
        SentimentIndex(20, "Paura di settembre", FIRST_OCTOBER - 24 * HOUR),
        SentimentIndex(33, "Paura del primo ottobre", FIRST_OCTOBER),
        SentimentIndex(44, "Paura del due ottobre", FIRST_OCTOBER + 24 * HOUR),
    ]


@given(
    parsers.re(
        r'^che "anna" ha il flusso "(?P<name>[^"]+)" con intervallo 60 minuti e modello "openrouter/deepseek-chat", '
        r"fonti indicatori, sentiment di alternative\.me e notizie RSS$"
    )
)
def discretionary_flow(story: TrialScenario, name: str) -> None:
    _discretionary(story, name)


# The estimate and the confirmation (R4.2.1).


@when(
    parsers.re(r'^"anna" chiede la prova di "(?P<name>[^"]+)" dal 1 al 3 ottobre 2026 su BTC con 1000 USDC virtuali$')
)
def ask_the_discretionary_trial(story: TrialScenario, name: str) -> None:
    story.flow = name
    story.ask_estimate(since=FIRST_OCTOBER, until=THIRD_OCTOBER, capital=Decimal(1000))


@then("vede 48 cicli, 48 chiamate al modello e il costo stimato")
def cycles_calls_and_cost(story: TrialScenario) -> None:
    assert story.estimate is not None
    cost = story.estimate.cost
    assert (story.estimate_cycles, cost.model_calls, cost.total_usd) == (48, 48, EXPECTED_COST)


@when('"anna" conferma la prova')
def confirm(story: TrialScenario) -> None:
    story.asked.append(story.trials.request(plan=story.trials.plan(flow=story.flow, capital=Decimal(1000))))


@given('"anna" ha poi rimosso la chiave del fornitore')
def key_removed(story: TrialScenario) -> None:
    command = RemoveProviderKeyCommand(ProviderName("openrouter").value)
    story.trials.platform.use_cases_of("anna").remove_provider_key.execute(command)


@then("la richiesta è rifiutata con il motivo che manca la chiave del fornitore")
def refused_without_key(story: TrialScenario) -> None:
    assert isinstance(story.error, FlowProviderKeyMissingError)
    assert "openrouter" in story.refused()


# The run (R4.2.1, R4.2.2).


@given('un ciclo vero di "gamma" delle 10:00 del 1 ottobre 2026 ha registrato i dati delle fonti')
def recorded_cycle(story: TrialScenario) -> None:
    cycle = CycleReference(story.trials.flow("anna", "gamma").id.value, TEN)
    story.trials.samples.add(
        (
            SourceSample(cycle, NEWS.name, "RSS", None, TEN, TEN, {"titolo": RECORDED_NEWS}),
            SourceSample(
                cycle, SENTIMENT.name, "alternative.me", None, TEN, TEN, {"classificazione": "Avidità registrata"}
            ),
        )
    )


@given("il fornitore rifiuta la chiave")
def key_rejected(story: TrialScenario) -> None:
    story.trials.model.failure = ModelKeyRejectedError(ProviderName("openrouter"))


@when(parsers.re(r'^il worker esegue la prova confermata di "(?P<name>[^"]+)"$'))
def run_the_confirmed_trial(story: TrialScenario, name: str) -> None:
    story.flow = name
    # The candle of 09:00 closes at a price of its own, the one of 10:00 at a price the instant cannot know yet.
    for hour, close in ((9, "61234"), (10, "77777")):
        at = FIRST_OCTOBER + hour * HOUR
        story.trials.history.named["BTC", at] = candle(at, "60000", close=close)
    story.before = story.state_of_the_platform()
    story.run(capital=Decimal(1000))


def _asked_at(story: TrialScenario, hour: int) -> str:
    """What the model received at the cycle of that hour of the first day."""
    return repr(story.trials.model.calls[hour].messages)


@then("il flusso vero non cambia: né memoria, né note, né cicli")
def real_flow_unchanged(story: TrialScenario) -> None:
    assert story.state_of_the_platform() == story.before
    assert len(story.trials.samples.samples) == 0


@then("il costo vero delle chiamate è nei cicli della prova")
def cost_in_the_cycles(story: TrialScenario) -> None:
    costs = [cycle.cost for cycle in story.cycles()]
    found = [each.cost_usd for each in costs if each is not None]
    assert found == [Decimal("0.001")] * 48


@then("il costo vero delle chiamate è nel risultato")
def cost_in_the_result(story: TrialScenario) -> None:
    figures = story.shown.statistics
    assert figures is not None
    assert figures.operations.model_cost_usd == Decimal("0.048")


@then('la prova è "fallita" con il motivo del fornitore')
def failed_for_the_provider(story: TrialScenario) -> None:
    trial = story.shown.trial
    assert (trial.status, trial.cycles_done) == (TrialStatus.FAILED, 1)
    assert "chiave del fornitore non valida" in str(trial.failure)


@then("per quell'istante il contesto usa i dati registrati")
def recorded_data_used(story: TrialScenario) -> None:
    assert RECORDED_NEWS in _asked_at(story, 10)
    assert "Avidità registrata" in _asked_at(story, 10)
    assert "Paura del primo ottobre" not in _asked_at(story, 10)
    assert RECORDED_NEWS not in _asked_at(story, 9)
    assert RECORDED_NEWS not in _asked_at(story, 11)


@then("gli indicatori vengono dalle candele chiuse prima dell'istante")
def indicators_from_closed_candles(story: TrialScenario) -> None:
    assert "61234" in _asked_at(story, 10)


@then("il sentiment di alternative.me è quello di quel giorno")
def sentiment_of_the_day(story: TrialScenario) -> None:
    assert "Paura del primo ottobre" in _asked_at(story, 10)
    assert "Paura del due ottobre" in _asked_at(story, 24)


@then(quoted('le notizie RSS sono assenti con il motivo "{reason}"'))
def news_absent(story: TrialScenario, reason: str) -> None:
    assert reason in _asked_at(story, 10)


@then("nessun dato successivo all'istante simulato arriva al modello")
def nothing_later(story: TrialScenario) -> None:
    before_ten = [_asked_at(story, hour) for hour in range(10)]
    assert not any(RECORDED_NEWS in asked or "Avidità registrata" in asked for asked in before_ten)
    assert "77777" not in _asked_at(story, 10)
    assert not any("Paura del due ottobre" in _asked_at(story, hour) for hour in range(24))


# The cutoff of the models (R4.2.5).


@given("che il catalogo dichiara per il modello il cutoff 1 luglio 2026")
def catalog_declares_the_cutoff(story: TrialScenario) -> None:
    _catalog(story, date(2026, 7, 1))


@given("che il catalogo non dichiara il cutoff del modello")
def catalog_silent(story: TrialScenario) -> None:
    _catalog(story)


@when('"anna" chiede la stima di una prova da giugno 2026')
def estimate_from_june(story: TrialScenario) -> None:
    story.ask_estimate(since=JUNE, until=JUNE + 48 * HOUR)


@then("la stima avvisa che il periodo precede il cutoff")
def estimate_warns(story: TrialScenario) -> None:
    assert story.estimate is not None
    assert story.estimate.notice.potentially_tainted


@when("il worker esegue la prova da giugno 2026")
def run_from_june(story: TrialScenario) -> None:
    story.run(since=JUNE, until=JUNE + 48 * HOUR)


@then(quoted('i risultati e la classifica la marcano "{mark}"'))
def results_and_ranking_marked(story: TrialScenario, mark: str) -> None:
    assert (story.shown.notice.message or "").startswith(mark)
    use_cases = story.trials.platform.use_cases_of("anna")
    [listed] = use_cases.list_trials.execute()
    assert listed.notice == story.shown.notice
    ranked = use_cases.rank_flows.execute(RankFlowsCommand(include_trials=True))
    [trial] = [each.trial for each in ranked if each.trial is not None]
    assert trial.notice == story.shown.notice


@when('"anna" indica per il modello il cutoff 1 marzo 2026')
def declare_the_cutoff(story: TrialScenario) -> None:
    command = SetModelCutoffCommand(OPENROUTER_MODEL, MARCH.date())
    story.trials.platform.use_cases_of("anna").set_model_cutoff.execute(command)


@when("il worker esegue la prova da marzo 2026")
def run_from_march(story: TrialScenario) -> None:
    # Asked in April, when the exchange still keeps the hourly candles of March.
    story.trials.now = story.trials.platform.now = MARCH + 31 * 24 * HOUR
    story.run(since=MARCH, until=MARCH + 48 * HOUR)


@then("la prova non è marcata")
def not_marked(story: TrialScenario) -> None:
    assert story.shown.trial.status is TrialStatus.COMPLETED
    assert story.shown.notice == NO_NOTICE


@then(quoted('la stima avvisa "{message}"'))
def estimate_says(story: TrialScenario, message: str) -> None:
    assert message == UNKNOWN_CUTOFF
    assert story.estimate is not None
    assert story.estimate.notice.message == message


@given('che "anna" ha anche il flusso classico "beta"')
def classic_too(story: TrialScenario) -> None:
    story.trials.add_flow("anna", "beta")


@then("la stima non ha costo di modello né avvisi di cutoff")
def no_cost_nor_warning(story: TrialScenario) -> None:
    assert story.estimate is not None
    cost = story.estimate.cost
    assert (cost.model_calls, cost.total_usd, story.estimate.notice) == (0, Decimal(0), NO_NOTICE)


# The MCP server.


def _tool(story: TrialScenario, tool: str, **arguments: object) -> dict[str, object]:
    answer = body_of(_mcp(story).call_as("anna", tool, arguments))
    story.tool_answers.append(answer)
    return answer


def _period(story: TrialScenario, since: datetime, until: datetime) -> dict[str, object]:
    flow_id = str(story.trials.flow("anna", story.flow).id.value)
    return {"flow_id": flow_id, "since": since.isoformat(), "until": until.isoformat()}


@when(parsers.re(r'^"anna" stima la prova di "(?P<name>[^"]+)" con gli strumenti MCP$'))
def estimate_with_tools(story: TrialScenario, name: str) -> None:
    story.flow = name
    _tool(story, "estimate_flow_trial", **_period(story, FIRST_OCTOBER, THIRD_OCTOBER))


@then("lo strumento dice 48 cicli, 48 chiamate al modello e il costo stimato")
def tool_estimate(story: TrialScenario) -> None:
    answer = story.tool_answers[-1]
    assert (answer["cycles"], answer["model_calls"]) == (48, 48)
    assert Decimal(str(answer["model_cost_usd"])) == EXPECTED_COST


@when('"anna" la avvia con conferma con gli strumenti MCP')
def start_with_confirmation(story: TrialScenario) -> None:
    started = _tool(story, "start_flow_trial", **_period(story, FIRST_OCTOBER, THIRD_OCTOBER), confirmed=True)
    assert started["status"] == "in coda"


@when("il worker esegue la coda delle prove")
def run_the_queue(story: TrialScenario) -> None:
    story.trials.run_queue()


@then('con gli strumenti MCP "anna" legge il costo vero delle chiamate')
def read_the_real_cost(story: TrialScenario) -> None:
    [listed] = json_objects(_tool(story, "list_trials")["trials"])
    detail = _tool(story, "read_trial", trial_id=listed["id"])
    statistics = json.loads(json.dumps(detail["statistics"]))
    assert Decimal(str(statistics["model_cost_usd"])) == Decimal("0.048")
    cycles = json_objects(_tool(story, "list_trial_cycles", trial_id=listed["id"])["cycles"])
    assert Decimal(str(cycles[0]["model_cost_usd"])) == Decimal("0.001")


@when('"anna" indica con gli strumenti MCP il cutoff 1 luglio 2026')
def declare_with_tools(story: TrialScenario) -> None:
    answer = _tool(story, "set_model_cutoff", model=OPENROUTER_MODEL, cutoff="2026-07-01")
    assert answer == {"model": OPENROUTER_MODEL, "cutoff": "2026-07-01"}


@when('"anna" stima con gli strumenti MCP una prova da giugno 2026')
def estimate_june_with_tools(story: TrialScenario) -> None:
    _tool(story, "estimate_flow_trial", **_period(story, JUNE, JUNE + 48 * HOUR))


@then("lo strumento avvisa che il periodo precede il cutoff")
def tool_warns(story: TrialScenario) -> None:
    answer = story.tool_answers[-1]
    assert (answer["potentially_tainted"], answer["cutoff_origin"]) == (True, "utente")


@when("un client senza accesso indica il cutoff di un modello")
def set_without_access(story: TrialScenario) -> None:
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "set_model_cutoff", "arguments": {}}}
    story.refusals.append(_mcp(story).post("/mcp", call).status_code)
