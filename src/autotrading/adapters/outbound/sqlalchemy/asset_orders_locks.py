from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from uuid import UUID

from sqlalchemy import Cast, Engine, Integer, cast, func, select

# The first of the two 32-bit numbers of the lock: the orders on the assets of the accounts, apart from other locks.
ASSET_ORDERS_SPACE = 779


class SqlAlchemyAssetOrdersLockAdapter:
    """Holds an asset of an account while an order of a flow is sent on it, with a PostgreSQL advisory lock: two flows
    never send orders on the same asset of an account together, across processes (R1.1.10, ADR
    aperture-e-chiusure-di-un-flusso-sulla-sua-quota).

    The lock belongs to the session of a connection kept while the order is sent, outside any transaction, and is
    released with the connection even if the worker dies. Not bound to a tenant: it names an account, and an account
    belongs to one tenant only.
    """

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @contextmanager
    def hold(self, account_id: UUID, asset: str) -> Iterator[None]:
        key = asset_orders_key(account_id, asset)
        with self._engine.connect() as connection:
            connection.execute(select(func.pg_advisory_lock(*key)))
            connection.commit()
            try:
                yield
            finally:
                connection.execute(select(func.pg_advisory_unlock(*key)))
                connection.commit()


def asset_orders_key(account_id: UUID, asset: str) -> tuple[Cast[int], Cast[int]]:
    """The account and the asset as the second number of the pair, the same in every process: two pairs that share it
    only wait on each other.
    """
    digest = sha256(account_id.bytes + asset.encode()).digest()
    held = int.from_bytes(digest[:4], "big", signed=True)
    return cast(ASSET_ORDERS_SPACE, Integer), cast(held, Integer)
