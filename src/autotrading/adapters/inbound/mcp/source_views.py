"""What the reading of the sources gives back: the catalog a flow chooses from, as the API gives it to the dashboard,
without the fields of configuration of the adapters (ADR strumenti-mcp-per-conti-operazioni-fonti-e-chiusura)."""

from dataclasses import dataclass

from autotrading.application.sources.source_offer import SourceOffer
from autotrading.domain.sources.source_adapter_declaration import SourceAdapterDeclaration
from autotrading.domain.sources.source_list_parameter import DeclaredParameter, SourceListParameter

NUMBER = "number"
LIST = "list"


@dataclass(frozen=True)
class SourceParameterChoiceView:
    value: int
    label: str


@dataclass(frozen=True)
class SourceParameterView:
    """A parameter of a source or of one of its adapters. `name` is the name create_flow and modify_flow take it by;
    kind: number, un numero intero, o list, una lista di interi, ciascuno fra minimum e maximum; choices: i soli valori
    ammessi, vuoto se vale l'intero intervallo; maximum_values: quanti valori ammette una lista."""

    name: str
    label: str
    kind: str
    default: int | list[int]
    minimum: int
    maximum: int
    choices: list[SourceParameterChoiceView]
    maximum_values: int | None
    description: str

    @classmethod
    def of(cls, parameter: DeclaredParameter) -> SourceParameterView:
        if isinstance(parameter, SourceListParameter):
            return cls(
                name=parameter.key,
                label=parameter.label,
                kind=LIST,
                default=list(parameter.default),
                minimum=parameter.minimum,
                maximum=parameter.maximum,
                choices=[],
                maximum_values=parameter.maximum_values,
                description=parameter.description,
            )
        return cls(
            name=parameter.key,
            label=parameter.label,
            kind=NUMBER,
            default=parameter.default,
            minimum=parameter.minimum,
            maximum=parameter.maximum,
            choices=[SourceParameterChoiceView(choice.value, choice.label) for choice in parameter.choices],
            maximum_values=None,
            description=parameter.description,
        )


@dataclass(frozen=True)
class SourceAdapterView:
    """An adapter of a source with every parameter a flow may set for it, those of the source included. `available`
    says whether the user may activate it; when not, `unavailable_reason` says why (R4.1.2)."""

    name: str
    description: str
    parameters: list[SourceParameterView]
    offers_history: bool
    available: bool
    unavailable_reason: str | None

    @classmethod
    def of(cls, offer: SourceOffer, adapter: SourceAdapterDeclaration) -> SourceAdapterView:
        reason = offer.missing_configuration(adapter)
        return cls(
            name=adapter.name,
            description=adapter.description,
            parameters=[SourceParameterView.of(each) for each in offer.source.parameters_of(adapter.name)],
            offers_history=adapter.offers_history,
            available=reason is None,
            unavailable_reason=reason,
        )


@dataclass(frozen=True)
class SourceView:
    name: str
    description: str
    per_asset: bool
    parameters: list[SourceParameterView]
    adapters: list[SourceAdapterView]

    @classmethod
    def of(cls, offer: SourceOffer) -> SourceView:
        source = offer.source
        return cls(
            name=source.name,
            description=source.description,
            per_asset=source.per_asset,
            parameters=[SourceParameterView.of(each) for each in source.definition.parameters],
            adapters=[SourceAdapterView.of(offer, adapter) for adapter in source.adapters],
        )


@dataclass(frozen=True)
class SourceListView:
    sources: list[SourceView]
