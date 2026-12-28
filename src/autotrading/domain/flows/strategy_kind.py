from enum import StrEnum

from autotrading.domain.flows.errors import UnknownStrategyKindError


class StrategyKind(StrEnum):
    """How a flow decides: with the agent, with a classic strategy of the catalog or with rules of the user (R7.1.1).

    A flow saved before the kinds existed is discretionary, and so is one created without a kind (ADR
    tipo-di-strategia-e-forza-relativa-deterministica).
    """

    DISCRETIONARY = "discrezionale"
    CLASSIC = "classica"
    RULE_BASED = "a_regole"

    @classmethod
    def named(cls, name: str | None) -> StrategyKind:
        """The kind by its name; no name is the discretionary kind."""
        if name is None:
            return cls.DISCRETIONARY
        kinds = {kind.value: kind for kind in cls}
        if name not in kinds:
            raise UnknownStrategyKindError(name, tuple(kinds))
        return kinds[name]

    @property
    def label(self) -> str:
        return _LABELS[self]


_LABELS = {
    StrategyKind.DISCRETIONARY: "Discrezionale",
    StrategyKind.CLASSIC: "Classica",
    StrategyKind.RULE_BASED: "A regole",
}
