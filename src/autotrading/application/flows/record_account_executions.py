from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import timedelta
from uuid import UUID

from autotrading.application.flows.errors import FlowLedgerIncompleteError
from autotrading.application.flows.ports import (
    AccountActivityPort,
    AccountExecutionsPort,
    FlowLedgerPort,
    FlowRepositoryPort,
    PlatformOrdersPort,
)
from autotrading.domain.flows.asset_quota import AssetQuota, QuotaBook
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.ledger import AccountLedger, FlowTotals, LedgerKeys, QuotaChange

# The exchange may publish an execution or a funding payment after a later one, and funding is paid at the turn of
# every hour: the window starts an hour before the cursor, and what is recorded already is read once (ADR 0076).
OVERLAP = timedelta(hours=1)


@dataclass(frozen=True, slots=True)
class RecordAccountExecutionsCommand:
    account_id: UUID


class RecordAccountExecutionsUseCase:
    """At every cycle, before anything reads the flows of the account: what the exchange added to the account since
    the last time enters the ledger, each execution given to its flow and added to its totals (ADR 0063), and the
    movements of the balance with them, from the same window (ADR movimenti-del-conto-nel-registro-con-cursore).

    The quotas of the shared assets move with it: one is born when an asset becomes shared, each execution of a flow
    moves its own, and they are gone when the asset is no longer shared (R1.1.10, ADR
    quote-dei-flussi-su-un-asset-condiviso). The account is read only for a quota to be born.

    Only what is new is read and written: the cycle never reads the whole history, of the exchange or of the ledger.
    The answer is what entered the ledger now, executions, funding and movements (R3.3.1).
    """

    def __init__(
        self,
        flows: FlowRepositoryPort,
        executions: AccountExecutionsPort,
        orders: PlatformOrdersPort,
        ledger: FlowLedgerPort,
        activity: AccountActivityPort,
    ) -> None:
        self._flows = flows
        self._executions = executions
        self._orders = orders
        self._ledger = ledger
        self._activity = activity

    def execute(self, command: RecordAccountExecutionsCommand) -> AccountLedger:
        account_id = command.account_id
        cursor = self._ledger.cursor(account_id)
        since = None if cursor is None else cursor - OVERLAP
        window = self._executions.execute(account_id, since)
        if not window.complete:
            raise FlowLedgerIncompleteError(account_id)
        # The quotas are read before what is recorded already: an execution recorded in between is then refused by
        # the comparison of the quotas, never applied to them twice.
        recorded_quotas = self._ledger.quotas_of(account_id)
        known = LedgerKeys() if since is None else self._ledger.recorded_since(account_id, since)
        unknown = known.unknown_in(window)
        flows = [flow for flow in self._flows.list() if flow.belongs_to(account_id)]
        totals = self._ledger.totals_of(flow.id for flow in flows)
        book = self._book_of(account_id, flows, recorded_quotas, totals)
        ledger = AccountLedger.attributed(
            flows, unknown, self._orders.orders_among(account_id, unknown.order_ids), totals, book
        )
        ledger = replace(ledger, quotas=QuotaChange(recorded_quotas, ledger.quotas.after))
        latest = ledger.latest or cursor
        if latest is None or (ledger.latest is None and not ledger.quotas.changed):
            return ledger
        return self._ledger.record(account_id, ledger, latest)

    def _book_of(
        self,
        account_id: UUID,
        flows: Sequence[Flow],
        recorded: tuple[AssetQuota, ...],
        totals: Mapping[FlowId, FlowTotals],
    ) -> QuotaBook:
        book = QuotaBook.of(account_id, flows, recorded)
        if not book.unborn:
            return book
        held = {flow_id: total.positions for flow_id, total in totals.items()}
        if not any(sizes.get(asset) for sizes in held.values() for asset in book.unborn):
            return book
        return book.born(held, self._activity.execute(account_id).positions)
