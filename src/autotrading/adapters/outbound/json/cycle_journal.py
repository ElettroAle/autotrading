from collections.abc import Mapping

from autotrading.adapters.outbound.json.json_document import json_document
from autotrading.application.agent.errors import ModelUnavailableError
from autotrading.application.flows.ports import (
    AgentDecisionPort,
    AgentResponsePort,
    CycleContext,
    CycleDecisions,
    ExecutionsAfterCloses,
    FailedModelCall,
    RiskReview,
    SourceReading,
    StrategyContext,
    StrategyDecisions,
)
from autotrading.domain.errors import AutotradingError
from autotrading.domain.flows.asset_universe import UniverseRefresh
from autotrading.domain.flows.call_cost import CallCost
from autotrading.domain.flows.cycle_flow import CycleFlow
from autotrading.domain.flows.cycle_record import FailedAttempt
from autotrading.domain.flows.cycle_step import CycleStep
from autotrading.domain.flows.memory_entry import AssetMemory
from autotrading.domain.flows.recorded_decision import RecordedDecision
from autotrading.domain.flows.selections import ActiveSource
from autotrading.domain.flows.strategy_decision import AssetDecision, StrategyDecision
from autotrading.domain.orders.failed_order_attempt import FailedOrderAttempt
from autotrading.domain.orders.waiting_order import WAITING, WaitingOrder

# The key of the document of the decision of a classic strategy, instead of the answer of the model (R7.1.1).
STRATEGY_DECISION = "decisione_della_strategia"


class JsonCycleJournalAdapter:
    """Describes for the record what each step produced, as JSON data, and the model call of a failed decision
    (R1.7.1, R1.4.6).

    Only the types of the cycle travel here: none of them carries a credential or a provider key.
    """

    def __init__(self, environment: str) -> None:
        self._environment = environment

    def describe(self, step: CycleStep, result: object) -> Mapping[str, object]:
        if isinstance(result, CycleFlow):
            return self._flow_of(result) if step is CycleStep.READ_FLOW_STATE else {"stato": _state_document(result)}
        if isinstance(result, CycleContext | StrategyContext):
            return _context_document(result)
        if isinstance(result, CycleDecisions | StrategyDecisions):
            return _decision_document(result)
        if isinstance(result, RiskReview | ExecutionsAfterCloses):
            return _orders_document(result)
        if step is CycleStep.COLLECT_SOURCES and isinstance(result, list):
            return {"fonti": [_reading_document(reading) for reading in result if isinstance(reading, SourceReading)]}
        return {
            "risultato": _executions_document(result) if step is CycleStep.ORDER_EXECUTION else json_document(result)
        }

    def call_cost(self, decision: object) -> CallCost | None:
        if not isinstance(decision, CycleDecisions):
            return None
        usage = decision.reply.usage
        return CallCost(usage.input_tokens, usage.output_tokens, decision.reply.cost_usd)

    def call_attempts(self, decision: object) -> int | None:
        if not isinstance(decision, CycleDecisions):
            return None
        return decision.reply.attempts

    def failed_call(self, error: AutotradingError) -> FailedModelCall | None:
        """Only a call that went out may have been charged; its usage is known when the provider reported it. Every
        call tried is an attempt, also one that never went out (R1.4.9).
        """
        if not isinstance(error, ModelUnavailableError):
            return None
        usage = error.usage
        if usage is None:
            return FailedModelCall(None, error.attempts, sent=error.sent)
        return FailedModelCall(CallCost(usage.input_tokens, usage.output_tokens, error.cost_usd), error.attempts)

    def recorded_decisions(self, decision: object) -> tuple[RecordedDecision, ...]:
        if isinstance(decision, StrategyDecisions):
            return decision.decision.recorded
        if not isinstance(decision, CycleDecisions):
            return ()
        return tuple(_recorded(each) for each in decision.reply.response.decisions)

    def received_memory(self, context: object) -> tuple[AssetMemory, ...] | None:
        if not isinstance(context, CycleContext):
            return None
        return context.question.memory

    def failed_attempts(self, step: CycleStep, result: object) -> tuple[FailedAttempt, ...]:
        """The orders and the protections sent again after a temporary error, each attempt that failed named by its
        asset; the access to the account has none.
        """
        if not isinstance(result, list | tuple):
            return ()
        return tuple(
            FailedAttempt(step, item.attempt, item.error_type, _attempt_message(item))
            for item in result
            if isinstance(item, FailedOrderAttempt)
        )

    def _flow_of(self, cycle_flow: CycleFlow) -> dict[str, object]:
        configuration = cycle_flow.configuration
        model = configuration.model
        return {
            "utente": str(cycle_flow.tenant_id.value),
            "flusso": cycle_flow.flow.name.value,
            "conto": cycle_flow.account_name,
            "exchange": cycle_flow.exchange,
            "ambiente": self._environment,
            "versione": configuration.version,
            "tipo_di_strategia": configuration.strategy_kind.value,
            "fornitore": None if model is None else model.name.partition("/")[0],
            "modello": None if model is None else model.name,
            "pesi_fonti": {
                ActiveSource(source.name, adapter.name).label: adapter.weight
                for source in configuration.sources
                for adapter in source.adapters
            },
            "stato": _state_document(cycle_flow),
            **_universe_document(cycle_flow.universe),
        }


def _universe_document(universe: UniverseRefresh | None) -> dict[str, object]:
    """What the cycle did with the automatic universe of the flow, only when it did something (R7.2.4)."""
    if universe is None:
        return {}
    update = universe.update
    if update is None:
        return {"universo": {"nota": universe.note}}
    return {
        "universo": {
            "nota": universe.note,
            "asset": list(update.assets),
            "entrati": list(update.entered),
            "usciti": list(update.exited),
        }
    }


def _context_document(context: CycleContext | StrategyContext) -> dict[str, object]:
    """The messages the model receives; for a classic flow, which calls no model, the strategy and its data (R7.1.1)."""
    if isinstance(context, StrategyContext):
        return {"strategia": context.strategy.name, "dati": len(context.data)}
    messages = context.prompt.messages()
    return {"messaggi": [{"ruolo": str(message.role), "contenuto": message.content} for message in messages]}


def _decision_document(decisions: CycleDecisions | StrategyDecisions) -> dict[str, object]:
    if isinstance(decisions, StrategyDecisions):
        return {STRATEGY_DECISION: _strategy_document(decisions.decision)}
    return _decisions_document(decisions.reply.response)


def _strategy_document(decision: StrategyDecision) -> dict[str, object]:
    """The decision of the strategy as the cycle shows it, instead of the answer of the model: for every asset the value
    read, its place and category, the position, the action and the reason (R7.1.1, R7.2.5).
    """
    return {
        "strategia": decision.strategy,
        "valore": decision.value_label,
        "nota": decision.note,
        "asset": [_asset_document(each) for each in decision.assets],
    }


def _asset_document(decision: AssetDecision) -> dict[str, object]:
    return {
        "asset": decision.asset,
        "posto": decision.place,
        "valore": None if decision.value is None else str(decision.value),
        "categoria": decision.category.value,
        "posizione": None if decision.position is None else decision.position.value,
        "azione": decision.action.value,
        "motivo": decision.reason,
    }


def _attempt_message(attempt: FailedOrderAttempt) -> str:
    return attempt.message if attempt.asset is None else f"{attempt.asset}: {attempt.message}"


def _state_document(cycle_flow: CycleFlow) -> object:
    return json_document(cycle_flow.state_view())


def _reading_document(reading: SourceReading) -> dict[str, object]:
    return {"fonte": reading.source, "dati": json_document(reading.data)}


def _decisions_document(response: AgentResponsePort) -> dict[str, object]:
    return {
        "risposta": response.raw,
        "decisioni": json_document(response.decisions),
        "scartate": json_document(response.discarded),
        "mancanti": list(response.missing),
    }


def _recorded(decision: AgentDecisionPort) -> RecordedDecision:
    return RecordedDecision.named(
        decision.asset,
        decision.action,
        _direction_of(decision),
        decision.confidence,
        decision.reasoning,
        motive=decision.motive,
        invalidation=_invalidation_of(decision),
    )


def _orders_document(result: RiskReview[object] | ExecutionsAfterCloses[object]) -> Mapping[str, object]:
    """The orders the risk check approved, or those the cycle executed with the openings checked after its closes and
    the liquidity each was checked with (R1.4.10, ADR aperture-controllate-dopo-le-chiusure-del-ciclo).
    """
    if isinstance(result, RiskReview):
        return {"esiti": json_document(result.outcomes), "ordini_approvati": len(result.orders)}
    return {
        "risultato": _executions_document(result.executions),
        "aperture_dopo_le_chiusure": json_document(result.openings),
        "liquidita_controllata": json_document(result.liquidity),
    }


def _executions_document(executions: object) -> object:
    """What the execution of the orders left, each as it is; an order at limit still on the book is told as waiting,
    beside its price and its expiry (R1.5.6, ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma).
    """
    if not isinstance(executions, tuple):
        return json_document(executions)
    return [
        {**_fields_document(each), "stato": WAITING} if isinstance(each, WaitingOrder) else json_document(each)
        for each in executions
    ]


def _fields_document(order: WaitingOrder) -> Mapping[str, object]:
    document = json_document(order)
    return document if isinstance(document, Mapping) else {}


def _invalidation_of(decision: AgentDecisionPort) -> str | None:
    # Only an opening and a reversal declare the idea their position stands on; an update changes the plan in force
    # (R5.3.5).
    return decision.intent_with(
        lambda _asset, _direction, _margin, _leverage, plan, _confidence: plan.invalidation,
        lambda _asset, _percent: None,
        lambda _asset: None,
        lambda _asset, _change: None,
        lambda _asset, _margin, _leverage, plan, _confidence: plan.invalidation,
    )


def _direction_of(decision: AgentDecisionPort) -> str | None:
    # Only an opening with its fields has a direction: any other decision, or an opening without them, holds. The
    # direction of a reversal is the opposite of the position open, which only the risk check knows (R1.4.10).
    return decision.intent_with(
        lambda _asset, direction, _margin, _leverage, _plan, _confidence: direction,
        lambda _asset, _percent: None,
        lambda _asset: None,
        lambda _asset, _change: None,
        lambda _asset, _margin, _leverage, _plan, _confidence: None,
    )
