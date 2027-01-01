"""The orders on an asset of an account, one flow at a time, as PostgreSQL holds them for every worker (R1.1.10, ADR
aperture-e-chiusure-di-un-flusso-sulla-sua-quota)."""

import threading
import time
from uuid import uuid4

import pytest
from sqlalchemy import Engine

from autotrading.adapters.outbound.sqlalchemy.asset_orders_locks import SqlAlchemyAssetOrdersLockAdapter

pytestmark = pytest.mark.integration

# Real seconds the first order keeps the asset, while the second one waits for it.
FIRST_ORDER_SECONDS = 0.3


def test_the_order_of_a_second_flow_waits_for_the_one_on_the_same_asset(database: Engine) -> None:
    lock, account_id = SqlAlchemyAssetOrdersLockAdapter(database), uuid4()
    holding = threading.Event()
    events: list[str] = []

    def first() -> None:
        with lock.hold(account_id, "SOL"):
            holding.set()
            time.sleep(FIRST_ORDER_SECONDS)
            events.append("primo ordine")

    running = threading.Thread(target=first)
    running.start()
    holding.wait()
    # Another asset of the account does not wait.
    with lock.hold(account_id, "BTC"):
        events.append("altro asset")
    with lock.hold(account_id, "SOL"):
        events.append("secondo ordine")
    running.join()

    assert events == ["altro asset", "primo ordine", "secondo ordine"]
