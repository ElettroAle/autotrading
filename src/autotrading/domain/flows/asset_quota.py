"""The quotas of the flows on the assets they share on an account (R1.1.10, ADR
quote-dei-flussi-su-un-asset-condiviso)."""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from uuid import UUID

from autotrading.domain.flows.account_activity import AccountActivity, AccountPosition
from autotrading.domain.flows.errors import QuotaPriceUnknownError
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.trade_side import TradeSide

ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class AssetQuota:
    """The part of a shared asset that belongs to a flow: size signed, positive for a long one."""

    flow_id: FlowId
    asset: str
    size: Decimal
    entry_price: Decimal
    leverage: int

    def position(self, mark_price: Decimal) -> AccountPosition:
        """The quota as the position of its flow, valued at the market price on its own entry."""
        size = abs(self.size)
        return AccountPosition(
            asset=self.asset,
            side=TradeSide.LONG if self.size > 0 else TradeSide.SHORT,
            size=size,
            margin=size * mark_price / self.leverage,
            unrealized_pnl=self.size * (mark_price - self.entry_price),
            leverage=self.leverage,
            entry_price=self.entry_price,
            mark_price=mark_price,
        )

    def filled(self, size: Decimal, price: Decimal, leverage: int | None) -> tuple[AssetQuota, Decimal]:
        """The quota after an execution of its flow, and the PnL realized on its own entry price: none while it grows,
        on the part it closes otherwise; what goes beyond its size opens the other side at the price executed.
        """
        total = self.size + size
        if self.size * size >= 0:
            entry = (self.size * self.entry_price + size * price) / total if total else price
            return replace(self, size=total, entry_price=entry, leverage=leverage or self.leverage), ZERO
        closed = min(abs(self.size), abs(size))
        realized = closed * (price - self.entry_price) * (1 if self.size > 0 else -1)
        if total * self.size >= 0:
            return replace(self, size=total), realized
        return replace(self, size=total, entry_price=price, leverage=leverage or self.leverage), realized


@dataclass(frozen=True, slots=True)
class AssetShare:
    """What an order of a flow on a shared asset is sent with: the quota of the flow, signed, its entry price and
    leverage, none without a quota, and the lowest leverage among the flows that have the asset (R1.1.10).
    """

    size: Decimal
    entry_price: Decimal
    leverage: int
    lowest_leverage: int


@dataclass(frozen=True, slots=True)
class HeldQuota:
    """The quota of a flow as its protections and their closings work on it: size signed, positive for a long one."""

    flow_id: UUID
    size: Decimal
    entry_price: Decimal
    leverage: int


@dataclass(frozen=True, slots=True)
class FlowHolding:
    """The quota of a flow as the account shows it, with the name of the flow: size signed (R1.1.10)."""

    flow_id: UUID
    flow_name: str
    size: Decimal
    entry_price: Decimal
    leverage: int


@dataclass(frozen=True, slots=True)
class SharedHolding:
    """A shared asset of an account as the account shows it: the sum of the quotas and the quotas."""

    asset: str
    size: Decimal
    quotas: tuple[FlowHolding, ...]


@dataclass(frozen=True, slots=True)
class SharedAsset:
    """An asset of an account with quotas of its flows."""

    account_id: UUID
    asset: str


@dataclass(frozen=True, slots=True)
class QuotaBook:
    """The shared assets of an account and the quotas of its flows on them: the one place that says which positions
    are of a flow. An asset not shared stays with the position of the exchange.
    """

    shared: frozenset[str] = frozenset()
    quotas: tuple[AssetQuota, ...] = ()
    # The market price of the assets the exchange shows no position of, as their quotas cancel each other out.
    marks: Mapping[str, Decimal] = field(default_factory=lambda: frozendict({}))

    @classmethod
    def of(cls, account_id: UUID, flows: Iterable[Flow], recorded: Iterable[AssetQuota]) -> QuotaBook:
        """An asset is shared when two or more flows holding the account have it, in their configuration or with a
        quota still open: a flow whose asset left its universe keeps its quota until it is closed. The quotas recorded
        of an asset no longer shared are gone.
        """
        quotas = tuple(recorded)
        holding = tuple(flow for flow in flows if flow.account_id == account_id and flow.status.holds_account)
        holders = {(flow.id, asset) for flow in holding for asset in flow.configuration.assets}
        holding_ids = {flow.id for flow in holding}
        holders |= {(quota.flow_id, quota.asset) for quota in quotas if quota.flow_id in holding_ids}
        shared = frozenset(asset for asset, count in Counter(asset for _, asset in holders).items() if count > 1)
        return cls(shared, tuple(quota for quota in quotas if quota.asset in shared))

    @property
    def unborn(self) -> frozenset[str]:
        """The shared assets no flow has a quota of."""
        return self.shared - {quota.asset for quota in self.quotas}

    def born(self, held: Mapping[FlowId, Mapping[str, Decimal]], positions: Iterable[AccountPosition]) -> QuotaBook:
        """The position open when an asset becomes shared is the quota of the flow whose executions made it, with the
        entry of the exchange; the other flows start from nothing.
        """
        shown = {position.asset: position for position in positions if position.asset in self.unborn}
        born = tuple(
            AssetQuota(flow_id, asset, sizes[asset], position.entry_price, position.leverage)
            for flow_id, sizes in held.items()
            for asset, position in shown.items()
            if sizes.get(asset, ZERO) != ZERO
        )
        return replace(self, quotas=self.quotas + born)

    def share_of(self, flow_id: FlowId, asset: str, flows: Iterable[Flow]) -> AssetShare:
        """The share of the flow on a shared asset, with the flows of the account that may hold it (R1.1.10)."""
        maxima = [flow.configuration.risk_limits.max_leverage for flow in flows if _has(flow, asset)]
        lowest = min(maxima + [quota.leverage for quota in self.quotas if quota.asset == asset])
        quota = self._quota_of(flow_id, asset)
        if quota is None:
            return AssetShare(ZERO, ZERO, lowest, lowest)
        return AssetShare(quota.size, quota.entry_price, quota.leverage, lowest)

    def held_on(self, asset: str) -> tuple[HeldQuota, ...]:
        """The quotas of the flows on the asset."""
        return tuple(
            HeldQuota(quota.flow_id.value, quota.size, quota.entry_price, quota.leverage)
            for quota in self.quotas
            if quota.asset == asset
        )

    def holdings(self, names: Mapping[FlowId, str]) -> tuple[SharedHolding, ...]:
        """The assets with quotas, by asset, each quota with the name of its flow, by name (R1.1.10)."""
        return tuple(
            SharedHolding(asset, self.net_of(asset), self._named(asset, names))
            for asset in sorted({quota.asset for quota in self.quotas})
        )

    def _named(self, asset: str, names: Mapping[FlowId, str]) -> tuple[FlowHolding, ...]:
        holdings = (
            FlowHolding(
                quota.flow_id.value,
                names.get(quota.flow_id, str(quota.flow_id.value)),
                quota.size,
                quota.entry_price,
                quota.leverage,
            )
            for quota in self._quotas_of_asset(asset)
        )
        return tuple(sorted(holdings, key=lambda holding: holding.flow_name))

    def filled(
        self, flow_id: FlowId, asset: str, size: Decimal, price: Decimal, leverage: int | None = None
    ) -> tuple[QuotaBook, Decimal]:
        """The book after an execution of the flow on a shared asset, and the PnL its quota realized."""
        current = self._quota_of(flow_id, asset) or AssetQuota(flow_id, asset, ZERO, price, leverage or 1)
        moved, realized = current.filled(size, price, leverage)
        others = tuple(quota for quota in self.quotas if (quota.flow_id, quota.asset) != (flow_id, asset))
        kept = (moved,) if moved.size != ZERO else ()
        return replace(self, quotas=others + kept), realized

    def net_of(self, asset: str) -> Decimal:
        """The signed sum of the quotas of the asset: what the one position of the exchange is."""
        return sum((quota.size for quota in self._quotas_of_asset(asset)), ZERO)

    def unmatched(self, positions: Iterable[AccountPosition]) -> Mapping[str, Decimal]:
        """The shared assets whose position on the exchange is not the sum of the quotas, each with the difference
        between the two (R1.1.10).
        """
        held = {
            position.asset: position.size if position.side is TradeSide.LONG else -position.size
            for position in positions
        }
        differences = {asset: held.get(asset, ZERO) - self.net_of(asset) for asset in self.shared}
        return frozendict({asset: difference for asset, difference in differences.items() if difference != ZERO})

    def shares(self, asset: str, amount: Decimal) -> tuple[tuple[FlowId, Decimal], ...]:
        """An amount the exchange paid on the net position of a shared asset, divided in proportion to the signed
        quotas; nothing to divide on when the quotas cancel each other out.
        """
        weights = [(quota.flow_id, quota.size) for quota in self._quotas_of_asset(asset)]
        return _divided(amount, weights)

    def closing_parts(self, asset: str, size: Decimal) -> tuple[tuple[FlowId, Decimal], ...]:
        """The part of each quota an execution on the account takes, signed as the execution: every quota loses the
        share of itself the execution takes of their sum.
        """
        return _divided(size, [(quota.flow_id, quota.size) for quota in self._quotas_of_asset(asset)])

    def offsetting_parts(self, asset: str, fraction: Decimal) -> tuple[tuple[FlowId, Decimal], ...]:
        """What closes the fraction of every quota of an asset whose quotas cancel each other out: no order goes to
        the exchange.
        """
        return tuple((quota.flow_id, -quota.size * fraction) for quota in self._quotas_of_asset(asset))

    def costs(self, asset: str, amount: Decimal, *, of_direction: bool) -> Mapping[FlowId, Decimal]:
        """A cost of an execution on the account, divided in proportion to the size of the quotas: of every quota of
        the asset, or only of those in the direction of the position, as for the cost of a liquidation (R1.1.10).
        """
        net = self.net_of(asset)
        charged = [
            (quota.flow_id, abs(quota.size))
            for quota in self._quotas_of_asset(asset)
            if not of_direction or quota.size * net > ZERO
        ]
        return frozendict(dict(_divided(amount, charged)))

    def priced(self, positions: Iterable[AccountPosition], marks: Mapping[str, Decimal]) -> QuotaBook:
        """The book with the market price its quotas are valued at: that of the position of the account, or the one
        read apart for an asset without a position.
        """
        shown = {position.asset: position.mark_price for position in positions}
        return replace(self, marks=frozendict({**marks, **shown}))

    def positions_of(self, flow: Flow, positions: Sequence[AccountPosition]) -> tuple[AccountPosition, ...]:
        """The positions of the flow: the exchange's on the assets it has alone, its quotas on the shared ones."""
        alone = tuple(
            position for position in flow.held(positions, lambda held: held.asset) if position.asset not in self.shared
        )
        if not flow.status.holds_account:
            return alone
        priced = self.priced(positions, self.marks)
        return alone + tuple(priced.valued(quota) for quota in self.quotas if quota.flow_id == flow.id)

    def valued(self, quota: AssetQuota) -> AccountPosition:
        """The quota as a position at the market price; never at the price of a past execution (ADR
        aperture-e-chiusure-di-un-flusso-sulla-sua-quota).
        """
        mark = self.marks.get(quota.asset)
        if mark is None:
            raise QuotaPriceUnknownError(quota.asset)
        return quota.position(mark)

    def activity_of(self, flow: Flow, activity: AccountActivity) -> AccountActivity:
        """The account as the flow sees it: with its positions alone, quotas in place of the shared ones."""
        return replace(activity, positions=self.positions_of(flow, activity.positions))

    def _quotas_of_asset(self, asset: str) -> tuple[AssetQuota, ...]:
        return tuple(quota for quota in self.quotas if quota.asset == asset)

    def _quota_of(self, flow_id: FlowId, asset: str) -> AssetQuota | None:
        return next((quota for quota in self.quotas if quota.flow_id == flow_id and quota.asset == asset), None)


def _divided(amount: Decimal, weights: Sequence[tuple[FlowId, Decimal]]) -> tuple[tuple[FlowId, Decimal], ...]:
    """The amount in proportion to the weights; the last share takes what the division leaves, so the shares add up
    to the amount. Nothing when the weights add up to nothing.
    """
    total = sum((weight for _, weight in weights), ZERO)
    if total == ZERO:
        return ()
    shares = [(flow_id, amount * weight / total) for flow_id, weight in weights[:-1]]
    rest = amount - sum((share for _, share in shares), ZERO)
    return (*shares, (weights[-1][0], rest))


def _has(flow: Flow, asset: str) -> bool:
    return flow.status.holds_account and asset in flow.configuration.assets
