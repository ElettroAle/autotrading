from uuid import UUID

from sqlalchemy import select

from autotrading.adapters.outbound.sqlalchemy.asset_orders_locks import asset_orders_key
from autotrading.adapters.outbound.sqlalchemy.scheduling import lock_key


def test_the_lock_of_a_flow_is_the_signed_bigint_of_the_first_half_of_its_id() -> None:
    assert lock_key(UUID("00000000-0000-0001-ffff-ffffffffffff")) == 1
    assert lock_key(UUID("ffffffff-ffff-ffff-0000-000000000000")) == -1
    assert lock_key(UUID("7fffffff-ffff-ffff-0000-000000000000")) == 2**63 - 1


def test_the_lock_of_an_asset_of_an_account_is_the_same_in_every_process_and_apart_from_the_others() -> None:
    account = UUID("00000000-0000-0001-ffff-ffffffffffff")

    def key(account_id: UUID, asset: str) -> list[str]:
        pair = asset_orders_key(account_id, asset)
        return [str(select(part).compile(compile_kwargs={"literal_binds": True})) for part in pair]

    first, again = key(account, "SOL"), key(account, "SOL")

    assert first == again
    assert key(account, "SOL")[0] == key(account, "BTC")[0]
    assert "779" in key(account, "SOL")[0]
    assert key(account, "SOL")[1] != key(account, "BTC")[1]
