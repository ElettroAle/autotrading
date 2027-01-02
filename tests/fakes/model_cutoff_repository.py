from collections.abc import Mapping
from datetime import date

from autotrading.domain.tenancy.tenant_id import TenantId

# The cutoffs every tenant declared for models, as the table keeps them.
type ModelCutoffStore = dict[TenantId, dict[str, date]]


class InMemoryModelCutoffRepositoryAdapter:
    """Bound to one tenant, like the real adapter under row level security."""

    def __init__(self, store: ModelCutoffStore, tenant_id: TenantId) -> None:
        self._cutoffs = store.setdefault(tenant_id, {})

    def declared(self) -> Mapping[str, date]:
        return dict(self._cutoffs)

    def declare(self, model: str, cutoff: date) -> None:
        self._cutoffs[model] = cutoff

    def withdraw(self, model: str) -> None:
        self._cutoffs.pop(model, None)
