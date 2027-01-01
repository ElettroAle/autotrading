"""Fake of the closing of quotas that cancel each other out: what a test gave for an asset, nothing otherwise."""

from decimal import Decimal
from uuid import UUID

from autotrading.application.flows.close_offset_quotas import OffsetQuotasClosing


class FakeOffsetQuotasClosingAdapter:
    def __init__(self) -> None:
        self.closings: dict[tuple[UUID, str], OffsetQuotasClosing] = {}
        self.asked: list[tuple[UUID, str, Decimal, Decimal]] = []

    def execute(self, account_id: UUID, asset: str, fraction: Decimal, price: Decimal) -> OffsetQuotasClosing | None:
        self.asked.append((account_id, asset, fraction, price))
        return self.closings.get((account_id, asset))
