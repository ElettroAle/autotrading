from collections.abc import Mapping

from autotrading.domain.errors import DomainError
from autotrading.domain.flows.flow_setting import FlowSetting


class FlowSettingError(DomainError):
    """A setting of a flow refused: the answer names the setting, so the user sees the reason beside it (R2.3.3)."""

    status_code = 422

    def __init__(self, reason: str, setting: FlowSetting) -> None:
        super().__init__(reason)
        self.setting = setting

    @property
    def details(self) -> Mapping[str, object]:
        return {"field": self.setting.value}


class FlowNameRequiredError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("nome del flusso obbligatorio", FlowSetting.NAME)


class ModelRequiredError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("modello obbligatorio", FlowSetting.MODEL)


class CycleIntervalOutOfRangeError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("intervallo di ciclo fuori da 1-1440 minuti", FlowSetting.CYCLE_MINUTES)


class CycleStartTimeInvalidError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("orario di partenza nella forma HH:MM, da 00:00 a 23:59", FlowSetting.CYCLE_START_TIME)


class CycleStartTimeIntervalError(FlowSettingError):
    # The status the ADR of the start time declares (ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca); the field
    # still names it.
    status_code = 400

    def __init__(self) -> None:
        super().__init__(
            "con un orario di partenza l'intervallo divide 24 ore o ne è un multiplo", FlowSetting.CYCLE_START_TIME
        )


class UniverseSizeOutOfRangeError(FlowSettingError):
    # A value out of the range of a field of the form, as the start time (ADR
    # universo-automatico-degli-asset-per-volume).
    status_code = 400

    def __init__(self) -> None:
        super().__init__("numero di asset da 1 a 100", FlowSetting.UNIVERSE_SIZE)


class UniverseVolumeDaysOutOfRangeError(FlowSettingError):
    status_code = 400

    def __init__(self) -> None:
        super().__init__("giorni di volume da 7 a 90", FlowSetting.UNIVERSE_VOLUME_DAYS)


class UniverseMinimumAgeOutOfRangeError(FlowSettingError):
    status_code = 400

    def __init__(self) -> None:
        super().__init__("età minima da 0 a 365 giorni", FlowSetting.UNIVERSE_MINIMUM_AGE)


class AssetsRequiredError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("almeno un asset è obbligatorio", FlowSetting.ASSETS)


class MaxLeverageRequiredError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("la leva massima è obbligatoria", FlowSetting.MAX_LEVERAGE)


class ExposureLimitRequiredError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("almeno un limite di esposizione è obbligatorio", FlowSetting.MAX_MARGIN_EXPOSURE)


class InvalidRiskLimitError(FlowSettingError):
    def __init__(self, label: str, setting: FlowSetting) -> None:
        super().__init__(f"limite di rischio non valido: {label}", setting)
        self.label = label


class TotalExposureOutOfRangeError(FlowSettingError):
    def __init__(self, setting: FlowSetting) -> None:
        super().__init__("l'esposizione complessiva massima va da 0,1 a 1000", setting)


class MaxConsecutiveFailuresOutOfRangeError(FlowSettingError):
    # The status the ADR of the maximum declares (ADR pausa-dopo-cicli-falliti-consecutivi); the field still names it.
    status_code = 400

    def __init__(self) -> None:
        super().__init__("il massimo di cicli falliti consecutivi va da 1 a 100", FlowSetting.MAX_CONSECUTIVE_FAILURES)


class MaxLossOutOfRangeError(FlowSettingError):
    def __init__(self, setting: FlowSetting) -> None:
        super().__init__("la perdita massima va da 0,1 a 100", setting)


class SourceWeightOutOfRangeError(FlowSettingError):
    def __init__(self, source: str) -> None:
        super().__init__(f"peso fuori da 1-10: {source}", FlowSetting.SOURCES)
        self.source = source


class RepeatedSourceError(FlowSettingError):
    def __init__(self, source: str) -> None:
        super().__init__(f"fonte ripetuta: {source}", FlowSetting.SOURCES)
        self.source = source


class SourceAdapterRequiredError(FlowSettingError):
    """An active source without an adapter: the answer names the source, so the user sees it beside it (R4.1.1)."""

    def __init__(self, source: str) -> None:
        super().__init__(f"scegli almeno un adapter della fonte {source}", FlowSetting.SOURCES)
        self.source = source

    @property
    def details(self) -> Mapping[str, object]:
        return {**super().details, "source": self.source}


class RepeatedSourceAdapterError(FlowSettingError):
    def __init__(self, source: str, adapter: str) -> None:
        super().__init__(f"adapter ripetuto nella fonte {source}: {adapter}", FlowSetting.SOURCES)
        self.source = source
        self.adapter = adapter


class AllocatedCapitalNotPositiveError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("il capitale allocato deve essere positivo", FlowSetting.ALLOCATED_CAPITAL)


class InvalidDefaultStopLossError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__(
            "lo stop loss predefinito va da 0,1 a 50, oppure 0 per non averlo", FlowSetting.DEFAULT_STOP_LOSS
        )


class InvalidDefaultTakeProfitError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("il take profit predefinito è maggiore di 0", FlowSetting.DEFAULT_TAKE_PROFIT)


class InvalidMinimumConfidenceError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("la confidenza minima va da 0 a 100", FlowSetting.MINIMUM_CONFIDENCE)


class MemoryDecisionsOutOfRangeError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("le decisioni della memoria vanno da 1 a 50", FlowSetting.MEMORY_DECISIONS)


class MemoryDaysOutOfRangeError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("i giorni della memoria vanno da 1 a 365", FlowSetting.MEMORY_DAYS)


class MemoryTextLengthNotPositiveError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("la lunghezza del motivo della memoria è un intero positivo", FlowSetting.MEMORY_TEXT_LENGTH)


class TrailingDistanceOutOfRangeError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("la distanza dello stop che segue va da 0,1 a 50", FlowSetting.TRAILING_STOP_DISTANCE)


class TrailingActivationNotPositiveError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("l'attivazione dello stop che segue è maggiore di 0", FlowSetting.TRAILING_STOP_ACTIVATION)


class TrailingActivationWithoutDistanceError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__(
            "l'attivazione richiede la distanza dello stop che segue", FlowSetting.TRAILING_STOP_ACTIVATION
        )


class TrailingBreakevenNotPositiveError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("il pareggio è maggiore di 0", FlowSetting.TRAILING_STOP_BREAKEVEN)


class ConsecutiveLossPartsApartError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__(
            "perdite consecutive massime, finestra delle perdite e durata del blocco si impostano insieme",
            FlowSetting.MAX_CONSECUTIVE_LOSSES,
        )


class MaxConsecutiveLossesBelowOneError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("le perdite consecutive massime sono almeno 1", FlowSetting.MAX_CONSECUTIVE_LOSSES)


class LossWindowBelowOneHourError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("la finestra delle perdite è di almeno 1 ora", FlowSetting.LOSS_WINDOW_HOURS)


class BlockBelowOneMinuteError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("la durata del blocco è di almeno 1 minuto", FlowSetting.BLOCK_MINUTES)


class LossCountScopeNotAllowedError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("l'ambito del conteggio è asset oppure flusso", FlowSetting.LOSS_COUNT_SCOPE)


class LimitWaitBelowMinimumError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("il tempo di attesa è di almeno 1 minuto", FlowSetting.LIMIT_WAIT)


class LimitWaitAboveCycleIntervalError(FlowSettingError):
    """A wait longer than the cycle: the next cycle would decide on a position still to form (R1.5.6)."""

    def __init__(self, cycle_minutes: int) -> None:
        super().__init__(
            f"il tempo di attesa non supera l'intervallo del ciclo: {cycle_minutes} minuti", FlowSetting.LIMIT_WAIT
        )
        self.cycle_minutes = cycle_minutes


class LimitWaitRequiredError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("l'esecuzione a limite richiede il tempo di attesa", FlowSetting.LIMIT_WAIT)


class LimitWaitWithoutLimitExecutionError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("il tempo di attesa vale solo con l'esecuzione a limite", FlowSetting.LIMIT_WAIT)


class CapitalAboveFreeCapitalError(FlowSettingError):
    def __init__(self, free_capital: str) -> None:
        super().__init__(f"capitale allocato oltre il capitale libero: {free_capital}", FlowSetting.ALLOCATED_CAPITAL)
        self.free_capital = free_capital


class CapitalAboveAvailableCapitalError(FlowSettingError):
    def __init__(self, available: str) -> None:
        super().__init__(f"capitale allocato oltre il capitale disponibile: {available}", FlowSetting.ALLOCATED_CAPITAL)
        self.available = available


class CapitalBelowFlowMinimumError(FlowSettingError):
    def __init__(self, minimum: str) -> None:
        super().__init__(f"capitale allocato sotto il minimo del flusso: {minimum}", FlowSetting.ALLOCATED_CAPITAL)
        self.minimum = minimum


class FlowWithoutProfitsError(DomainError):
    """The flow is worth no more than its capital: a cash-out would close its positions and free nothing (R3.4.1)."""

    status_code = 409

    def __init__(self, flow_name: str) -> None:
        super().__init__(f"{flow_name} non ha profitti da incassare")
        self.flow_name = flow_name


class CashOutCapitalOutOfRangeError(DomainError):
    """The capital a cash-out leaves to the flow is above zero and below its value, or nothing is freed (R3.4.1)."""

    def __init__(self, value: str) -> None:
        super().__init__(f"il capitale indicato è maggiore di 0 e minore del valore del flusso, {value}")
        self.value = value


class FlowCommandNotAllowedError(DomainError):
    status_code = 409

    def __init__(self, command: str, status: str) -> None:
        super().__init__(f"comando {command} non ammesso per un flusso {status}")
        self.command = command
        self.status = status


class OpeningsNotSuspendedError(DomainError):
    """A resume of the openings of a flow that are not suspended for maximum loss (R3.2.2)."""

    status_code = 409

    def __init__(self, flow: str) -> None:
        super().__init__(f"le aperture di {flow} non sono sospese")
        self.flow = flow


class ArchiveOnlyStoppedError(DomainError):
    status_code = 409

    def __init__(self) -> None:
        super().__init__("si archivia solo un flusso fermo")


class ArchivedFlowNotModifiableError(DomainError):
    status_code = 409

    def __init__(self) -> None:
        super().__init__("un flusso archiviato non si modifica")


class FlowAssignmentMissingError(DomainError):
    """Only a draft lacks account, allocated capital or assets: any other flow trades with them (ADR 0124)."""

    status_code = 409

    def __init__(self, missing: tuple[str, ...]) -> None:
        listed = missing[0] if len(missing) == 1 else ", ".join(missing[:-1]) + " e " + missing[-1]
        super().__init__(f"{listed} {'mancante' if len(missing) == 1 else 'mancanti'}")
        self.missing = missing


class AccountNotChangeableError(FlowSettingError):
    def __init__(self) -> None:
        super().__init__("il conto di un flusso non si cambia", FlowSetting.ACCOUNT)


class CapitalNotChangeableError(FlowSettingError):
    """Out of draft the capital changes only with its own command, which keeps its history (R1.1.7)."""

    def __init__(self) -> None:
        super().__init__(
            "il capitale allocato di un flusso avviato si cambia con il comando del capitale",
            FlowSetting.ALLOCATED_CAPITAL,
        )


class InvalidClosedPositionError(DomainError):
    """A closed position the exchange cannot have shown: a defect of whoever reads it."""

    status_code = 500

    def __init__(self) -> None:
        super().__init__("posizione chiusa non valida")


class SourceNotSelectedError(DomainError):
    """A source the configuration of the cycle does not select: the cycle goes on without it (R1.2.5)."""

    status_code = 404

    def __init__(self, source: str) -> None:
        super().__init__(f"fonte non attiva nel flusso: {source}")
        self.source = source


class OpenPositionsNeedConfirmationError(DomainError):
    status_code = 409

    def __init__(self) -> None:
        super().__init__("il conto ha posizioni aperte che resteranno sull'exchange senza gestione")


class OperatingFlowsNeedConfirmationError(DomainError):
    """The flows active or paused on the account are stopped by the removal, so it waits for a confirmation (R1.1.8)."""

    status_code = 409

    def __init__(self, flows: tuple[str, ...]) -> None:
        super().__init__("il conto ha flussi attivi o in pausa che verranno fermati: " + ", ".join(flows))
        self.flows = flows


class FlowPositionsLeftOpenError(DomainError):
    """A position of a flow of the account the exchange did not close: the account is not removed (R1.1.8)."""

    status_code = 409

    def __init__(self, positions: tuple[tuple[str, str], ...]) -> None:
        listed = ", ".join(f"{asset} ({reason})" for asset, reason in positions)
        super().__init__(f"posizioni dei flussi rimaste aperte, conto non rimosso: {listed}")
        self.positions = positions


class InvalidScheduleError(DomainError):
    """An anchor without time zone or an interval that is not positive: a defect of whoever plans the cycles."""

    status_code = 500

    def __init__(self) -> None:
        super().__init__("pianificazione dei cicli non valida")


class InvalidCallCostError(DomainError):
    """Negative tokens or a negative cost: a defect of whoever reads the usage of the model."""

    status_code = 500

    def __init__(self) -> None:
        super().__init__("costo della chiamata al modello non valido")


class InvalidPageNumberError(DomainError):
    def __init__(self) -> None:
        super().__init__("numero di pagina non valido: le pagine partono da 1")


class InvalidStatisticsPeriodError(DomainError):
    """A period of the statistics the user cannot have meant (R2.2.6)."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"periodo non valido: {reason}")
        self.reason = reason


class UnknownStatisticsPeriodError(InvalidStatisticsPeriodError):
    def __init__(self, periods: tuple[str, ...]) -> None:
        super().__init__("scegliere tra " + ", ".join(periods))


class BoundsOutsideRangeError(InvalidStatisticsPeriodError):
    def __init__(self) -> None:
        super().__init__("inizio e fine valgono solo per un intervallo")


class RangeBoundsRequiredError(InvalidStatisticsPeriodError):
    def __init__(self) -> None:
        super().__init__("un intervallo ha l'inizio e la fine")


class RangeEndingBeforeStartError(InvalidStatisticsPeriodError):
    def __init__(self) -> None:
        super().__init__("l'inizio è successivo alla fine")


class InvalidCycleFilterError(DomainError):
    """A filter of the cycles of a flow with a value the cycles never have (R6.4.4)."""


class UnknownCycleOutcomeError(InvalidCycleFilterError):
    def __init__(self, outcomes: tuple[str, ...]) -> None:
        super().__init__("esito non valido: scegliere tra " + ", ".join(outcomes))
        self.outcomes = outcomes


class UnknownCycleDecisionError(InvalidCycleFilterError):
    def __init__(self, decisions: tuple[str, ...]) -> None:
        super().__init__("decisione non valida: scegliere tra " + ", ".join(decisions))
        self.decisions = decisions


class InvalidRecordedDecisionError(DomainError):
    """A decision of the agent the cycle cannot record as it is (R6.4.4, R6.5.4)."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"decisione registrata non valida: {reason}")


class DirectionWithoutOpeningError(InvalidRecordedDecisionError):
    def __init__(self, direction: str, action: str) -> None:
        super().__init__(f"direzione {direction} su un'azione {action}")
        self.direction = direction
        self.action = action


class DecisionConfidenceOutOfRangeError(InvalidRecordedDecisionError):
    def __init__(self, confidence: int, lowest: int, highest: int) -> None:
        super().__init__(f"confidenza fuori da {lowest}-{highest}")
        self.confidence = confidence
        self.lowest = lowest
        self.highest = highest


class UnknownDecisionActionError(InvalidRecordedDecisionError):
    def __init__(self, action: str) -> None:
        super().__init__(f"azione sconosciuta: {action}")
        self.action = action


class UnknownDecisionDirectionError(InvalidRecordedDecisionError):
    def __init__(self, direction: str) -> None:
        super().__init__(f"direzione sconosciuta: {direction}")
        self.direction = direction


class InvalidDecisionFilterError(DomainError):
    """A filter of the history of the decisions of a flow with a value no decision has (R6.5.5)."""


class UnknownFilteredActionError(InvalidDecisionFilterError):
    def __init__(self, actions: tuple[str, ...]) -> None:
        super().__init__("azione non valida: scegliere tra " + ", ".join(actions))
        self.actions = actions


class UnknownFilteredDirectionError(InvalidDecisionFilterError):
    def __init__(self, directions: tuple[str, ...]) -> None:
        super().__init__("direzione non valida: scegliere tra " + ", ".join(directions))
        self.directions = directions


class InvalidClosedPositionFilterError(DomainError):
    """A filter of the closed positions of a flow with a value no position has (R6.4.4)."""


class UnknownPositionSideError(InvalidClosedPositionFilterError):
    def __init__(self, sides: tuple[str, ...]) -> None:
        super().__init__("direzione non valida: scegliere tra " + ", ".join(sides))
        self.sides = sides


class UnknownPositionResultError(InvalidClosedPositionFilterError):
    def __init__(self, results: tuple[str, ...]) -> None:
        super().__init__("risultato non valido: scegliere tra " + ", ".join(results))
        self.results = results


class VersionWithoutFlowError(DomainError):
    """A configuration version is numbered within its flow: without the flow it names nothing (R2.5.1)."""

    def __init__(self) -> None:
        super().__init__("la versione richiede un flusso")


class StrategyModelMissingError(DomainError):
    """A strategy file without a model: a draft cannot exist without the model that decides (R2.5.2)."""

    status_code = 422

    def __init__(self) -> None:
        super().__init__("modello mancante")


class RankingWithoutEquityError(DomainError):
    """A flow enters the ranking of a period only with a cycle in it (R2.4.2)."""

    def __init__(self) -> None:
        super().__init__("nessun ciclo del flusso nel periodo della classifica")


class FlowCredentialsMissingError(DomainError):
    """The opened credentials of the account lack a field its exchange reads (Bug 284)."""

    def __init__(self) -> None:
        super().__init__("credenziali del conto incomplete")


class UnknownPromptPlaceholderError(FlowSettingError):
    """A placeholder the system prompt names but the registry does not declare (R1.4.8)."""

    def __init__(self, placeholder: str) -> None:
        super().__init__(f'il segnaposto "{placeholder}" non esiste', FlowSetting.SYSTEM_PROMPT)
        self.placeholder = placeholder


class MalformedSystemPromptError(FlowSettingError):
    """A brace without its pair: a literal brace is written twice, {{ or }} (R1.4.8)."""

    def __init__(self) -> None:
        super().__init__(
            "parentesi graffa senza la sua coppia: per scriverla nel testo raddoppiala", FlowSetting.SYSTEM_PROMPT
        )


class EmergencyScopeAmbiguousError(DomainError):
    """An emergency closing covers one flow, one account or every flow: never a flow and an account at once
    (R3.2.3).
    """

    def __init__(self) -> None:
        super().__init__("indicare un flusso o un conto, non entrambi")


class UnknownStrategyKindError(FlowSettingError):
    """A kind of strategy the flows do not know (R7.1.1)."""

    def __init__(self, kind: str, kinds: tuple[str, ...]) -> None:
        super().__init__(
            f'tipo di strategia "{kind}" non valido: scegliere tra ' + ", ".join(kinds), FlowSetting.STRATEGY_KIND
        )
        self.kind = kind


class RuleBasedStrategyUnavailableError(FlowSettingError):
    """The strategy on the rules of the user is declared but not developed yet (R7.1.2, ADR
    tipo-di-strategia-e-forza-relativa-deterministica).
    """

    def __init__(self) -> None:
        super().__init__("strategia a regole non ancora disponibile", FlowSetting.STRATEGY_KIND)


class ClassicStrategyRequiredError(FlowSettingError):
    """A classic flow decides with a strategy of the catalog: without it nothing decides (R7.1.1)."""

    def __init__(self) -> None:
        super().__init__("un flusso classico indica la strategia del catalogo", FlowSetting.CLASSIC_STRATEGY)


class UnknownClassicStrategyError(FlowSettingError):
    """A strategy the catalog does not have (R7.1.1)."""

    def __init__(self, strategy: str) -> None:
        super().__init__(f'la strategia "{strategy}" non è nel catalogo', FlowSetting.CLASSIC_STRATEGY)
        self.strategy = strategy


class UnknownStrategyPresetError(FlowSettingError):
    """A preset configuration the strategy does not have (R7.1.1)."""

    def __init__(self, preset: str) -> None:
        super().__init__(f'la configurazione predefinita "{preset}" non esiste', FlowSetting.CLASSIC_STRATEGY)
        self.preset = preset


class StrategyParameterError(FlowSettingError):
    """A parameter of the strategy refused: the answer names the parameter, so the reason shows under its field."""

    def __init__(self, reason: str, parameter: str) -> None:
        super().__init__(reason, FlowSetting.STRATEGY_PARAMETERS)
        self.parameter = parameter

    @property
    def details(self) -> Mapping[str, object]:
        return {"field": f"{FlowSetting.STRATEGY_PARAMETERS.value}.{self.parameter}"}


class UnknownStrategyParameterError(StrategyParameterError):
    def __init__(self, parameter: str) -> None:
        super().__init__(f'il parametro "{parameter}" non è della strategia', parameter)


class StrategyParameterOutOfRangeError(StrategyParameterError):
    """A value outside the values the parameter admits: the reason is the values admitted, as the panel shows them
    (R7.1.1).
    """

    def __init__(self, parameter: str, allowed: str) -> None:
        super().__init__(allowed, parameter)
        self.allowed = allowed


class StrongAndWeakBeyondAssetsError(StrategyParameterError):
    """The strong and the weak of the relative strength are assets of the flow: together never more than them
    (R7.2.5).
    """

    def __init__(self, parameter: str) -> None:
        super().__init__("forti più deboli non superano gli asset del flusso", parameter)


class CalmAndAgitatedBeyondAssetsError(StrategyParameterError):
    """The calm and the agitated of the low volatility are assets of the flow: together never more than them
    (R7.2.7).
    """

    def __init__(self, parameter: str) -> None:
        super().__init__("calmi più agitati non superano gli asset del flusso", parameter)


class QuotaPriceUnknownError(DomainError):
    """A quota cannot be valued without the market price of its asset: never at a past price (R1.1.10)."""

    status_code = 503

    def __init__(self, asset: str) -> None:
        super().__init__(f"prezzo di mercato di {asset} non disponibile per valutare le quote")


class TrialPeriodNotPastError(DomainError):
    def __init__(self) -> None:
        super().__init__("il periodo del replay deve essere passato")


class TrialPeriodEmptyError(DomainError):
    def __init__(self) -> None:
        super().__init__("il periodo della prova finisce prima di cominciare")


class TrialPeriodTooLongError(DomainError):
    def __init__(self, days: int) -> None:
        super().__init__(f"il periodo della prova dura al più {days} giorni")
        self.days = days


class TrialPeriodUnavailableError(DomainError):
    def __init__(self) -> None:
        super().__init__("l'exchange non conserva più le candele orarie di quel periodo: scegli un inizio più recente")


class TrialIntervalTooShortError(DomainError):
    def __init__(self, minutes: int) -> None:
        super().__init__(f"la prova richiede un intervallo del flusso di almeno {minutes} minuti")
        self.minutes = minutes


class TrialStrategyNotClassicError(DomainError):
    def __init__(self) -> None:
        super().__init__(
            "la prova sullo storico è disponibile solo con una strategia classica: le prove dei flussi discrezionali "
            "non sono ancora disponibili"
        )


class TrialCapitalNotPositiveError(DomainError):
    def __init__(self) -> None:
        super().__init__("il capitale virtuale della prova deve essere positivo")


class TrialSlippageOutOfRangeError(DomainError):
    def __init__(self) -> None:
        super().__init__("lo slippage della prova è maggiore di 0% e minore di 100%")
