from collections.abc import Mapping
from uuid import UUID

from autotrading.application.errors import ApplicationError
from autotrading.domain.errors import ErrorScope
from autotrading.domain.flows.asset_universe import UniverseRefresh
from autotrading.domain.flows.flow_setting import FlowSetting
from autotrading.domain.flows.flow_state import PositionMismatch
from autotrading.domain.italian_text import number_text


class FlowSettingRefusedError(ApplicationError):
    """A setting of a flow the other contexts refuse: the answer names the setting, so the user sees the reason beside
    it (R2.3.3).
    """

    status_code = 422

    def __init__(self, reason: str, setting: FlowSetting) -> None:
        super().__init__(reason)
        self.setting = setting

    @property
    def details(self) -> Mapping[str, object]:
        return {"field": self.setting.value}


class FlowNameInUseError(FlowSettingRefusedError):
    status_code = 409

    def __init__(self) -> None:
        super().__init__("nome già usato da un altro flusso", FlowSetting.NAME)


class FlowAccountNotFoundError(ApplicationError):
    """The same answer for an account that does not exist and for one of another tenant (R0.1.3)."""

    status_code = 404

    def __init__(self) -> None:
        super().__init__("conto non trovato")


class AssetNotTradableError(FlowSettingRefusedError):
    def __init__(self, assets: tuple[str, ...]) -> None:
        super().__init__("asset non negoziabile sull'exchange: " + ", ".join(assets), FlowSetting.ASSETS)
        self.assets = assets


class AccountToRemoveNotFoundError(ApplicationError):
    """The account to remove is unknown, of another tenant or already removed: the same answer as every account
    route gives (R0.1.3)."""

    status_code = 404

    def __init__(self) -> None:
        super().__init__("non trovato")


class FlowCredentialsNotOpenedError(ApplicationError):
    """The worker cannot open the sealed credentials of the account to learn its address."""

    status_code = 500

    def __init__(self) -> None:
        super().__init__("credenziali del conto non leggibili")


class FlowCredentialsFieldMissingError(ApplicationError):
    """The opened credentials of the account lack a field the reader of its exchange names (Bug 284)."""

    status_code = 500

    def __init__(self) -> None:
        super().__init__("credenziali del conto incomplete")


class FlowCredentialsRefusedError(ApplicationError):
    """The exchange refuses the credentials a cycle proves, with its reason already masked: the cycle names the account
    in the error it raises.
    """

    status_code = 422

    def __init__(self, reason: str) -> None:
        super().__init__("credenziali rifiutate dall'exchange")
        self.reason = reason


class FlowExchangeUnavailableError(ApplicationError):
    status_code = 503

    def __init__(self) -> None:
        super().__init__("exchange non raggiungibile, riprovare")


class InvalidFlowSettingError(FlowSettingRefusedError):
    """A model, a source or one of their parameters the platform does not admit for the flow, with the reason."""

    def __init__(self, reason: str, setting: FlowSetting) -> None:
        super().__init__(reason, setting)
        self.reason = reason


class FlowCredentialsRejectedError(ApplicationError):
    """The exchange refuses the credentials of the account of the flow: it repeats until the user replaces them, and
    pauses every active flow of the account (R1.2.4).
    """

    status_code = 422
    declared_permanent = True

    def __init__(self, account: str, account_id: UUID, reason: str) -> None:
        super().__init__(f"credenziali del conto non valide: {account} ({reason})")
        self.account = account
        self.account_id = account_id
        self.reason = reason

    @property
    def scope(self) -> ErrorScope:
        return ErrorScope(account_id=self.account_id)


class FlowNotFoundError(ApplicationError):
    """The same answer for a flow that does not exist and for one of another tenant (R0.1.3)."""

    status_code = 404

    def __init__(self) -> None:
        super().__init__("flusso non trovato")


class FlowVersionNotFoundError(ApplicationError):
    status_code = 404

    def __init__(self, version: int) -> None:
        super().__init__(f"versione di configurazione non trovata: {version}")
        self.version = version


class AssetWithOpenPositionError(FlowSettingRefusedError):
    """The flow would leave a position it no longer follows: it is closed first, then the asset removed (R1.1.3)."""

    status_code = 409

    def __init__(self, assets: tuple[str, ...]) -> None:
        super().__init__("posizione aperta sull'asset da togliere: " + ", ".join(assets), FlowSetting.ASSETS)
        self.assets = assets


class AssetUnderVerificationError(ApplicationError):
    """The procedure of verification runs on an asset of the flow: a cycle would mix its orders with the procedure's
    and pause the flow for a position it did not open (R0.4.1, ADR 0079)."""

    status_code = 409

    def __init__(self, asset: str) -> None:
        super().__init__(f"procedura di verifica in corso su {asset}")
        self.asset = asset


class OperationsCursorInvalidError(ApplicationError):
    """The `after` of a page of operations is not one the platform gave (ADR 0074)."""

    status_code = 422

    def __init__(self) -> None:
        super().__init__("pagina delle operazioni non valida")


class UnattributableCursorInvalidError(ApplicationError):
    """The `cursor` of a page of the record of what no flow explains is not one the platform gave (ADR
    movimenti-non-spiegati-nel-riquadro-del-conto)."""

    status_code = 422

    def __init__(self) -> None:
        super().__init__("pagina dei movimenti non spiegati non valida")


class FlowPositionMismatchError(ApplicationError):
    """The position of the account on an asset of the flow is not the one the ledger of the flow expects: someone
    else traded it, so the flow sends no order and pauses until the user looks at it (Bug 155, ADR 0064).
    """

    status_code = 409
    declared_permanent = True

    def __init__(self, mismatch: PositionMismatch) -> None:
        super().__init__(
            f"posizione {mismatch.asset} diversa da quella del flusso: "
            f"attesa {number_text(mismatch.expected)}, sul conto {number_text(mismatch.held)}"
        )
        self.mismatch = mismatch


class FlowQuotaConflictError(ApplicationError):
    """Another reading of the account moved the quotas of its shared assets meanwhile: nothing was recorded, and the
    next reading starts from what is there (R1.1.10).
    """

    status_code = 409

    def __init__(self) -> None:
        super().__init__("quote del conto aggiornate nel frattempo, riprovare")


class FlowLedgerIncompleteError(ApplicationError):
    """Part of the executions of the account is gone from the exchange before the platform recorded it: the totals of
    its flows can no longer be trusted, so every active flow of the account pauses (ADR 0063).
    """

    status_code = 409
    declared_permanent = True

    def __init__(self, account_id: UUID) -> None:
        super().__init__("registro delle esecuzioni incompleto")
        self.account_id = account_id

    @property
    def scope(self) -> ErrorScope:
        return ErrorScope(account_id=self.account_id)


class FlowProviderKeyMissingError(InvalidFlowSettingError):
    """The model of the flow needs a key of its provider the tenant has not registered (R1.4.1)."""

    def __init__(self, provider: str) -> None:
        super().__init__(f"nessuna chiave registrata per il fornitore: {provider}", FlowSetting.MODEL)


class CycleFlowNotFoundError(ApplicationError):
    """The same answer for a flow that does not exist and for one of another tenant (R0.1.3, R1.7.3)."""

    status_code = 404

    def __init__(self) -> None:
        super().__init__("flusso non trovato")


class CycleNotFoundError(ApplicationError):
    status_code = 404

    def __init__(self) -> None:
        super().__init__("ciclo non trovato")


class UnrecordableDocumentError(ApplicationError):
    """A step described its result with a value that is not JSON data: a defect of the journal (R1.7.1)."""

    status_code = 500

    def __init__(self, kind: str) -> None:
        super().__init__(f"documento del ciclo non registrabile: {kind}")


class FlowModelCatalogUnavailableError(ApplicationError):
    """The catalog of the models cannot be read now: the model of a flow cannot be checked (ADR 0103)."""

    status_code = 503

    def __init__(self) -> None:
        super().__init__("catalogo dei modelli non disponibile")


class HistoryCursorInvalidError(ApplicationError):
    """The `after` of a page of a history is not one the platform gave (R2.5.1, ADR 0138)."""

    status_code = 422

    def __init__(self) -> None:
        super().__init__("pagina dello storico non valida")


class ReconciliationAlarmNotOpenError(ApplicationError):
    """The user confirms an account whose balance raised no alarm, or one already confirmed (R3.3.1)."""

    status_code = 409

    def __init__(self, account_name: str) -> None:
        super().__init__(f"il conto {account_name} non ha un allarme di riconciliazione aperto")
        self.account_name = account_name


class FlowNotActiveError(ApplicationError):
    """A cycle asked for now on a flow that runs no cycles: paused, stopped or a draft (R6.5.2)."""

    status_code = 409

    def __init__(self) -> None:
        super().__init__("il flusso non è attivo")


class CycleInProgressError(ApplicationError):
    """A cycle asked for now while another cycle of the flow runs: two never overlap (R1.2.2, R6.5.2)."""

    status_code = 409

    def __init__(self) -> None:
        super().__init__("un ciclo del flusso è già in corso")


class FlowKeyExpiredError(ApplicationError):
    """A cycle asked for now on a flow whose account or model uses an expired key: the flows of the key go in pause
    instead (R6.2.2, ADR controllo-giornaliero-delle-scadenze)."""

    status_code = 409

    def __init__(self) -> None:
        super().__init__("una chiave del flusso è scaduta")


class OnDemandCycleFailedError(ApplicationError):
    """A cycle asked for now stopped by a permanent error: recorded and the flow paused by the worker, which gives its
    reason back (R6.5.2, R1.2.4). The cycle the request asked for did not complete because of what it depends on."""

    status_code = 424

    def __init__(self, reason: str) -> None:
        super().__init__(f"ciclo fallito: {reason}")
        self.reason = reason


class CycleWorkerUnavailableError(ApplicationError):
    """The worker, the only service that runs the cycles, cannot be reached or answers in an unexpected shape."""

    status_code = 503

    def __init__(self) -> None:
        super().__init__("servizio di esecuzione non raggiungibile, riprovare")


class UniverseVolumesUnavailableError(ApplicationError):
    """The market data of the universe could not be read from the exchange of the account (R7.2.4): temporary unless
    the exchange says otherwise."""

    status_code = 503

    def __init__(self) -> None:
        super().__init__("volumi non disponibili")


class UniverseNotUpdatedError(ApplicationError):
    """The first universe of a flow could not be chosen: without a list before it the cycle does not decide (R7.2.4,
    ADR universo-automatico-degli-asset-per-volume)."""

    status_code = 503

    def __init__(self, reason: str) -> None:
        super().__init__(UniverseRefresh.failed(reason).note)


class EquityReadingNotRecordedError(ApplicationError):
    """The values of the flows read between the cycles could not be written: the curve misses those points (R2.2.8)."""

    status_code = 503

    def __init__(self) -> None:
        super().__init__("valore dei flussi non registrato")


class TrialNotFoundError(ApplicationError):
    status_code = 404

    def __init__(self) -> None:
        super().__init__("prova non trovata")


class TrialNotCancellableError(ApplicationError):
    status_code = 409

    def __init__(self, status: str) -> None:
        super().__init__(f"la prova è {status}: si annulla solo una prova in coda o in esecuzione")


class TrialNotConfirmedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__("la prova parte solo con la conferma: chiedi prima la stima, poi richiedila confermando")


class TrialCapitalRequiredError(ApplicationError):
    def __init__(self) -> None:
        super().__init__("indica il capitale virtuale: il flusso non ha un capitale allocato")


class TrialAssetsRequiredError(ApplicationError):
    def __init__(self) -> None:
        super().__init__("indica gli asset della prova: il flusso non ne ha")


class TrialHistoryUnavailableError(ApplicationError):
    status_code = 503

    def __init__(self, reason: str) -> None:
        super().__init__(f"storico del mercato non disponibile: {reason}")
