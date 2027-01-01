from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from autotrading.domain.flows.account_exposure import AccountExposure, AccountExposureLimit
from autotrading.domain.flows.asset_quota import QuotaBook
from autotrading.domain.flows.cycle_account import CycleAccount
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId


@dataclass(frozen=True, slots=True)
class AccountExposureReading:
    """What a cycle reads of the exposure of the account of its flow: with a limit, the limit and the exposure of every
    flow of the account; with the option of the flow on, the exposure of the other flows for its agent (R5.5.5).

    Without either nothing is computed, and the cycle goes as before.
    """

    limit: AccountExposureLimit | None = None
    of_account: AccountExposure = field(default_factory=AccountExposure)
    of_others: AccountExposure | None = None

    @classmethod
    def of(
        cls,
        flow: Flow,
        flows: Sequence[Flow],
        account: CycleAccount,
        percent: Decimal | None,
        quotas: QuotaBook,
    ) -> AccountExposureReading:
        """The positions and the balance are those of the one reading of the account at the start of the cycle; on
        a shared asset every quota counts on its side, without offsetting the others (R1.1.10).
        """
        limit = None if percent is None else AccountExposureLimit(percent, account.balance, account.currency)
        of_account = AccountExposure() if limit is None else _exposure_of(account, quotas, _holders(flow, flows))
        of_others = (
            _exposure_of(account, quotas, _holders(flow, flows, excluding=flow.id))
            if flow.configuration.account_exposure_for_agent
            else None
        )
        return cls(limit, of_account, of_others)


def _exposure_of(account: CycleAccount, quotas: QuotaBook, flows: Sequence[Flow]) -> AccountExposure:
    assets = frozenset(asset for flow in flows for asset in flow.configuration.assets) - quotas.shared
    marks = {position.asset: position.mark_price for position in account.positions}
    counted = {flow.id for flow in flows}
    own = (
        quota.position(marks.get(quota.asset, quota.last_price)) for quota in quotas.quotas if quota.flow_id in counted
    )
    return AccountExposure.of(account.positions, assets).plus(AccountExposure.of(own, quotas.shared))


def _holders(flow: Flow, flows: Iterable[Flow], excluding: FlowId | None = None) -> tuple[Flow, ...]:
    """The flows of the account of the flow neither archived nor in draft, the attribution of the free capital (ADR
    capitale-libero-al-netto-del-valore-dei-flussi), but the one left out."""
    account_id = flow.assigned_account_id
    return tuple(
        other
        for other in flows
        if other.belongs_to(account_id) and other.status.holds_account and other.id != excluding
    )
