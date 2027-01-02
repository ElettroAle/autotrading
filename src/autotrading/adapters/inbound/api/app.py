from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated

import fastapi
from fastapi import APIRouter, Depends, FastAPI, Request, Response, Security
from fastapi.security import HTTPBearer
from pydantic import BaseModel

from autotrading.adapters.inbound.api.account_total import account_total_router
from autotrading.adapters.inbound.api.accounts import accounts_router
from autotrading.adapters.inbound.api.alerts import alerts_router
from autotrading.adapters.inbound.api.asset_universes import asset_universes_router
from autotrading.adapters.inbound.api.assets import assets_router
from autotrading.adapters.inbound.api.capital_changes import capital_changes_router
from autotrading.adapters.inbound.api.closed_positions import closed_positions_router
from autotrading.adapters.inbound.api.cycles import cycles_router
from autotrading.adapters.inbound.api.decisions import decisions_router
from autotrading.adapters.inbound.api.emergency_closings import emergency_closings_router
from autotrading.adapters.inbound.api.equity import equity_router
from autotrading.adapters.inbound.api.errors import AuthenticationNotConfiguredError, install_error_responses
from autotrading.adapters.inbound.api.exchanges import exchanges_router
from autotrading.adapters.inbound.api.flow_ranking import flow_ranking_router
from autotrading.adapters.inbound.api.flow_state import flow_state_router
from autotrading.adapters.inbound.api.flow_statistics import flow_statistics_router
from autotrading.adapters.inbound.api.flows import flows_router
from autotrading.adapters.inbound.api.forecast_accuracy import forecast_accuracy_router
from autotrading.adapters.inbound.api.history import history_router
from autotrading.adapters.inbound.api.mail_server import mail_server_router
from autotrading.adapters.inbound.api.models import models_router
from autotrading.adapters.inbound.api.notification_channels import notification_channels_router
from autotrading.adapters.inbound.api.notification_email import notification_email_router
from autotrading.adapters.inbound.api.notification_inbox import notification_inbox_router
from autotrading.adapters.inbound.api.operations import operations_router
from autotrading.adapters.inbound.api.orders import orders_router
from autotrading.adapters.inbound.api.provider_keys import provider_keys_router
from autotrading.adapters.inbound.api.reconciliation import reconciliation_router
from autotrading.adapters.inbound.api.source_credentials import source_credentials_router
from autotrading.adapters.inbound.api.sources import sources_router
from autotrading.adapters.inbound.api.telegram import telegram_router
from autotrading.adapters.inbound.api.tenant_use_cases import TenantUseCases
from autotrading.adapters.inbound.api.trials import trials_router
from autotrading.adapters.inbound.api.verifications import verifications_router
from autotrading.application.tenancy.errors import NotAuthenticatedError
from autotrading.application.tenancy.ports import AccessTokenVerifierPort, LoginEndpointsPort
from autotrading.application.tenancy.resolve_tenant import ResolveTenantCommand, ResolveTenantUseCase
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId

ENVIRONMENT_HEADER = "X-Autotrading-Environment"
BEARER_PREFIX = "bearer "
LOGIN_SCHEME = "OAuth2"
LOGIN_SCOPE_DESCRIPTION = "accesso ad AutoTrading"


@dataclass(frozen=True, slots=True)
class HealthReport:
    version: str
    environment: str


@dataclass(frozen=True, slots=True)
class Authentication:
    """The login the OpenAPI page offers and who verifies the tokens it obtains (ADR 0016, ADR 0073)."""

    client_id: str
    scope: str
    verifier: AccessTokenVerifierPort
    login: LoginEndpointsPort


class Identity(BaseModel):
    user_id: str
    tenant_id: str


type ApiApplication = FastAPI


def create_api(
    health: HealthReport,
    resolve_tenant: ResolveTenantUseCase,
    for_tenant: Callable[[TenantId], TenantUseCases],
    authentication: Authentication | None = None,
) -> FastAPI:
    # Read from the module at each call: the telemetry, installed first, replaces it with its instrumented subclass
    # (ADR telemetria-opentelemetry-verso-grafana-cloud).
    api = fastapi.FastAPI(title="AutoTrading", swagger_ui_init_oauth=_swagger_login(authentication))
    install_error_responses(api)
    _declare_environment_on_every_response(api, health)
    _publish_login(api, authentication)

    @api.get("/health")
    def read_health() -> dict[str, str]:
        return {"version": health.version, "environment": health.environment}

    def current_user(request: Request) -> UserId:
        token = _bearer_token(request)
        # Without an identity provider nobody gets in: the platform fails closed.
        if authentication is None:
            raise AuthenticationNotConfiguredError
        return authentication.verifier.verify(token).user()

    # Every function of the platform lives on this router, so none is reachable without an identity (R0.1.1).
    protected = APIRouter(dependencies=[Security(_security_scheme(authentication)), Depends(current_user)])

    def tenant_of_request(user_id: Annotated[UserId, Depends(current_user)]) -> TenantId:
        return resolve_tenant.execute(ResolveTenantCommand(user_id))

    def use_cases_of_request(tenant_id: Annotated[TenantId, Depends(tenant_of_request)]) -> TenantUseCases:
        return for_tenant(tenant_id)

    @protected.get("/me")
    def read_identity(
        user_id: Annotated[UserId, Depends(current_user)], tenant_id: Annotated[TenantId, Depends(tenant_of_request)]
    ) -> Identity:
        return Identity(user_id=user_id.value, tenant_id=str(tenant_id.value))

    protected.include_router(accounts_router(use_cases_of_request, current_user))
    protected.include_router(account_total_router(use_cases_of_request))
    protected.include_router(reconciliation_router(use_cases_of_request))
    protected.include_router(alerts_router(use_cases_of_request))
    protected.include_router(exchanges_router(use_cases_of_request))
    protected.include_router(orders_router(use_cases_of_request, current_user))
    protected.include_router(verifications_router(use_cases_of_request, current_user))
    protected.include_router(sources_router(use_cases_of_request))
    protected.include_router(source_credentials_router(use_cases_of_request))
    protected.include_router(provider_keys_router(use_cases_of_request))
    protected.include_router(models_router(use_cases_of_request))
    protected.include_router(telegram_router(use_cases_of_request))
    # Before the routes of one flow, whose identifier would otherwise take the place of its fixed path (R3.2.3).
    protected.include_router(emergency_closings_router(use_cases_of_request, current_user))
    protected.include_router(notification_email_router(use_cases_of_request))
    protected.include_router(mail_server_router(use_cases_of_request))
    protected.include_router(notification_channels_router(use_cases_of_request))
    protected.include_router(notification_inbox_router(use_cases_of_request))
    # The fixed readings of the flows before the reading of one flow, whose identifier would take their path (Bug 690).
    protected.include_router(cycles_router(use_cases_of_request))
    protected.include_router(flow_ranking_router(use_cases_of_request))
    # Before the actions on one flow, whose action would take the place of the trials (R4.2.1).
    protected.include_router(trials_router(use_cases_of_request))
    protected.include_router(flows_router(use_cases_of_request, current_user))
    protected.include_router(capital_changes_router(use_cases_of_request))
    protected.include_router(assets_router(use_cases_of_request))
    protected.include_router(asset_universes_router(use_cases_of_request))
    protected.include_router(flow_state_router(use_cases_of_request))
    protected.include_router(closed_positions_router(use_cases_of_request))
    protected.include_router(flow_statistics_router(use_cases_of_request))
    protected.include_router(forecast_accuracy_router(use_cases_of_request))
    protected.include_router(operations_router(use_cases_of_request))
    protected.include_router(decisions_router(use_cases_of_request))
    protected.include_router(equity_router(use_cases_of_request))
    protected.include_router(history_router(use_cases_of_request))
    api.include_router(protected)
    return api


def _declare_environment_on_every_response(api: FastAPI, health: HealthReport) -> None:
    # A middleware covers every answer, errors included, so no response can leave without the environment (R0.1.4).
    @api.middleware("http")
    async def declare_environment(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response = await call_next(request)
        response.headers[ENVIRONMENT_HEADER] = health.environment
        return response


def _bearer_token(request: Request) -> str:
    authorization = request.headers.get("Authorization", "")
    if not authorization.lower().startswith(BEARER_PREFIX):
        raise NotAuthenticatedError
    token = authorization[len(BEARER_PREFIX) :].strip()
    if not token:
        raise NotAuthenticatedError
    return token


def _security_scheme(authentication: Authentication | None) -> HTTPBearer:
    # The scheme only names the login on the OpenAPI page; the token is read and verified by current_user.
    if authentication is None:
        return HTTPBearer(auto_error=False)
    return HTTPBearer(scheme_name=LOGIN_SCHEME, auto_error=False)


def _publish_login(api: FastAPI, authentication: Authentication | None) -> None:
    """The OpenAPI page offers only Authorization Code + PKCE, at the endpoints the issuer declares (ADR 0073).

    The issuer's discovery also lists the implicit flow, deprecated: its flows are never copied to the page.
    """
    if authentication is None:
        return
    login = authentication.login
    scope = authentication.scope
    generate = api.openapi

    def openapi() -> dict[str, object]:
        schema = generate()
        endpoints = login.endpoints()
        schema["components"]["securitySchemes"][LOGIN_SCHEME] = {
            "type": "oauth2",
            "flows": {
                "authorizationCode": {
                    "authorizationUrl": endpoints.authorization_url,
                    "tokenUrl": endpoints.token_url,
                    "scopes": {scope: LOGIN_SCOPE_DESCRIPTION},
                }
            },
        }
        return schema

    # FastAPI documents this override to customise the OpenAPI document; mypy sees it as assigning a method.
    api.openapi = openapi  # type: ignore[method-assign]


def _swagger_login(authentication: Authentication | None) -> dict[str, object] | None:
    if authentication is None:
        return None
    return {
        "clientId": authentication.client_id,
        "usePkceWithAuthorizationCodeGrant": True,
        "scopes": authentication.scope,
    }
