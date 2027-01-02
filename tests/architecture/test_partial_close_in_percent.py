"""ADR-chiusura-parziale-in-percentuale (R5.4.1): a close takes a percentage of the position, from 1 to 100.

The option «Chiusura parziale» is a part of the versioned configuration of the flow, off by default, in every entry;
with it off the rigid format and the default system prompt offer no percentage and the agent closes only whole, while
the manual close takes the percentage whatever the option. With it on the agent reads the percentage with the decision
«chiudi», which the rigid format and the default system prompt name;
the risk check of flows measures a close of a part on the size and the price of the position and on the exchange
minimum, in one point of its domain; the order reduce only takes that part of the position, sized in one point of the
domain of orders; the manual close of the API and of the MCP tool takes the same percentage on the same command.
"""

import inspect
from dataclasses import fields
from pathlib import Path
from typing import get_type_hints

from autotrading.adapters.inbound.api import flows as api_flows
from autotrading.adapters.inbound.api import orders as api_orders
from autotrading.adapters.inbound.api import strategy_document
from autotrading.adapters.inbound.mcp import flow_requests, flow_views, position_tools
from autotrading.adapters.outbound.sqlalchemy import flow_repository
from autotrading.application.agent import ask_agent, ask_flow_agent
from autotrading.application.agent.ask_agent import AskAgentUseCase
from autotrading.application.flows import check_risk, compose_cycle_context
from autotrading.application.flows import ports as flow_ports
from autotrading.application.flows.create_flow import CreateFlowCommand
from autotrading.application.flows.import_flow_strategy import ImportFlowStrategyCommand
from autotrading.application.flows.modify_flow import ModifyFlowCommand
from autotrading.application.orders import close_position
from autotrading.application.orders import ports as order_ports
from autotrading.application.orders.close_exchange_position import ExchangeClosing
from autotrading.application.orders.close_position import ClosePositionCommand
from autotrading.domain.agent import agent_response
from autotrading.domain.agent import errors as agent_errors
from autotrading.domain.agent.answer_format import DECISIONS_FORMAT, PARTIAL_CLOSE_DECISIONS_FORMAT
from autotrading.domain.flows import configuration_difference, risk_check
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.flow_setting import FlowSetting
from autotrading.domain.flows.flow_strategy import FlowStrategy
from autotrading.domain.flows.risk_check import RiskState
from autotrading.domain.flows.risk_outcome import ApprovedClose
from autotrading.domain.flows.system_prompt import DEFAULT_SYSTEM_PROMPT, PARTIAL_CLOSE_SYSTEM_PROMPT
from autotrading.domain.orders import errors as order_errors
from autotrading.domain.orders import held_position
from autotrading.domain.orders.order_outcome import OrderOutcome

SOURCES = Path(__file__).resolve().parents[2] / "src" / "autotrading"
RANGE_REASON = "percentuale di chiusura da 1 a 100"
RESIDUAL_REASON = "residuo sotto il minimo dell'exchange: chiusa tutta"
FIELD = "percentuale"
OPTION = "partial_close"
OFF_REASON = "chiusura parziale non attiva nel flusso"


def modules_containing(text: str) -> set[Path]:
    return {path for path in SOURCES.rglob("*.py") if text in path.read_text("utf-8")}


def modules_defining(name: str) -> set[Path]:
    return modules_containing(f"def {name}(")


def test_adr_chiusura_parziale_the_range_is_refused_once_by_the_agent_and_once_by_the_orders() -> None:
    assert modules_containing(RANGE_REASON) == {
        Path(inspect.getfile(agent_errors)),
        Path(inspect.getfile(order_errors)),
    }


def decision_properties(schema: object) -> dict[str, object]:
    assert isinstance(schema, dict)
    properties: dict[str, object] = schema["properties"]["decisioni"]["items"]["properties"]
    return properties


def test_adr_chiusura_parziale_the_agent_reads_the_percentage_named_by_the_rigid_format_and_the_prompt() -> None:
    decision = decision_properties(PARTIAL_CLOSE_DECISIONS_FORMAT.schema)

    assert agent_response.CLOSING_PERCENT == FIELD
    assert decision[FIELD] == {"type": ["integer", "null"]}
    assert f'"{FIELD}":' in PARTIAL_CLOSE_SYSTEM_PROMPT
    assert "sempre totale" not in PARTIAL_CLOSE_SYSTEM_PROMPT


def test_adr_chiusura_parziale_with_the_option_off_the_format_and_the_prompt_offer_no_percentage() -> None:
    assert FIELD not in decision_properties(DECISIONS_FORMAT.schema)
    assert FIELD not in DEFAULT_SYSTEM_PROMPT
    assert "decisions_format(partial_close=command.partial_close)" in inspect.getsource(ask_agent)
    assert "partial_close=command.partial_close" in inspect.getsource(AskAgentUseCase.execute).split("read(")[1]
    assert "question.partial_close" in inspect.getsource(ask_flow_agent)
    assert f"{OPTION}=configuration.{OPTION}" in inspect.getsource(compose_cycle_context)


def test_adr_chiusura_parziale_the_option_off_is_refused_once_by_the_agent() -> None:
    assert modules_containing(OFF_REASON) == {Path(inspect.getfile(agent_errors))}


def test_adr_chiusura_parziale_the_option_is_versioned_and_off_by_default() -> None:
    for owner in (FlowConfiguration, FlowStrategy):
        assert get_type_hints(owner)[OPTION] is bool
        assert next(field for field in fields(owner) if field.name == OPTION).default is False
    assert FlowSetting.PARTIAL_CLOSE.value == OPTION
    assert f"configuration.{OPTION}" in inspect.getsource(configuration_difference)
    assert f"default_system_prompt({OPTION}=self.{OPTION})" in inspect.getsource(FlowConfiguration)


def test_adr_chiusura_parziale_every_entry_carries_the_option() -> None:
    assert get_type_hints(CreateFlowCommand)[OPTION] is bool
    assert get_type_hints(ImportFlowStrategyCommand)[OPTION] is bool
    assert get_type_hints(ModifyFlowCommand)[OPTION] == bool | None
    for module in (api_flows, strategy_document, flow_requests, flow_views):
        assert f"{OPTION}=" in inspect.getsource(module)
    assert f'document.get("{OPTION}", False)' in inspect.getsource(flow_repository)


def test_adr_chiusura_parziale_the_manual_close_does_not_read_the_option() -> None:
    assert OPTION not in inspect.getsource(close_position)


def test_adr_chiusura_parziale_the_decision_hands_the_percentage_to_the_close_of_flows() -> None:
    closing = get_type_hints(flow_ports.AgentDecisionPort.intent_with)["closing"]

    assert closing.__args__[:-1] == (str, int | None)


def test_adr_chiusura_parziale_the_part_is_measured_in_one_point_of_the_domain_of_flows() -> None:
    assert modules_containing(RESIDUAL_REASON) == {Path(inspect.getfile(risk_check))}
    assert "open_sizes" in {field.name for field in fields(RiskState)}
    assert "intent.is_partial" in inspect.getsource(check_risk)


def test_adr_chiusura_parziale_the_approved_close_hands_its_fraction_to_the_order() -> None:
    closing = get_type_hints(order_ports.ApprovedOrderPort.order_with)["closing"]

    assert "fraction" in {field.name for field in fields(ApprovedClose)}
    assert closing.__args__[-2].__name__ == "Decimal"


def test_adr_chiusura_parziale_the_size_of_the_part_is_decided_in_one_point_of_the_domain_of_orders() -> None:
    assert modules_defining("closing_size") == {Path(inspect.getfile(held_position))}
    callers = {path.name for path in modules_containing(".closing_size(")}
    # The account of a trial sizes the part as a flow does, on the same method (R4.2.3).
    assert callers == {"execute_flow_orders.py", "close_exchange_position.py", "replay_account.py"}


def test_adr_chiusura_parziale_the_manual_close_takes_the_percentage_on_the_same_command() -> None:
    assert "percent" in {field.name for field in fields(ClosePositionCommand)}
    assert "ClosePositionCommand(account_id, coin, user_id, percent)" in inspect.getsource(api_orders)
    assert "ClosePositionCommand(account_id, coin, user_of_request(), percent)" in inspect.getsource(position_tools)


def test_adr_chiusura_parziale_a_close_that_takes_the_whole_position_enters_the_history() -> None:
    # «Chiusura che diventa totale»: the worker decides whether the close takes the whole position, the answer says it.
    assert get_type_hints(ExchangeClosing)["whole_position"] is bool
    assert get_type_hints(OrderOutcome)["whole_position"] == bool | None
    assert "if outcome.whole_position:" in inspect.getsource(close_position)
    assert "is_whole" not in inspect.getsource(close_position)
