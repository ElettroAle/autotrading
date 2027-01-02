"""ADR-server-mcp-in-un-container-proprio-con-accesso-entra: the library `mcp` lives in the inbound folder of the MCP
server alone; no tool reads, records,
rotates or removes the credentials of accounts, sources or AI providers, nor shows keys or secrets.
"""

import ast
import inspect
import json
import re
from dataclasses import fields, replace
from pathlib import Path

import pytest
from mcp.types import Tool

from autotrading.adapters.inbound.mcp.access import TenantTokenVerifier
from autotrading.adapters.inbound.mcp.configuration import SHORTEST_AUTHORIZATION_KEY
from autotrading.adapters.inbound.mcp.use_cases import McpUseCases
from autotrading.application.tenancy.ports import AccessTokenVerifierPort
from tests.fakes.sources import FakeSentimentAdapter
from tests.support.architecture import (
    SOURCE_ROOT,
    TECHNOLOGY_LIBRARIES,
    Rule,
    SourceModule,
    source_modules,
    violations_of,
)
from tests.support.mcp_session import CREDENTIAL_WORDS, McpSession, body_of, credential_exposures, schema_names
from tests.support.platform import Platform
from tests.support.source_keys import API_KEY

LIBRARY = "mcp"
LIBRARY_FOLDER = "adapters/inbound/mcp"
# Every reading and every operation on the flows the ADR lists, by the name of its tool, and those the API added after
# it (.claude/rules/tech-mcp.md): the memory of the flow (R5.3.4), the automatic universe of a flow and its list of
# today (R7.2.4).
TOOLS_OF_THE_ADR = {
    "list_flows",
    "get_flow",
    "read_flow_state",
    "list_closed_positions",
    "list_cycles",
    "read_cycle",
    "read_flow_memory",
    "read_flow_statistics",
    "rank_flows",
    "list_accounts",
    "create_flow",
    "import_flow_strategy",
    "duplicate_flow",
    "modify_flow",
    "start_flow",
    "pause_flow",
    "resume_flow",
    "stop_flow",
    "archive_flow",
    "cash_out_profits",
    "change_allocated_capital",
    "run_cycle_now",
    "resume_flow_openings",
    "read_flow_universe",
    "preview_asset_universe",
    # The equity curve of a flow with its values between the cycles (R2.2.8).
    "read_flow_equity",
    # The flows of an account together (R2.2.9, ADR-vista-complessiva-del-conto-come-lettura-dalle-letture-registrate).
    "read_account_total",
}
# The only tool besides the readings and operations on the flows (ADR-strumento-mcp-per-la-notifica-di-un-agente).
NOTIFICATION_TOOLS = {"send_notification"}
# The tool that opens a simulated account, on the registration of the API (ADR-strumento-mcp-per-il-conto-simulato).
ACCOUNT_TOOL = "create_simulated_account"
ACCOUNT_TOOLS_MODULE = f"{LIBRARY_FOLDER}/account_tools.py"
# The margin mode of an account, on the use case of the API (R6.3.6, ADR
# margine-isolato-o-in-comune-scelto-per-conto).
MARGIN_MODE_TOOL = "set_account_margin_mode"
# The live state of an account, the ledger of a flow, the sources a flow may have and the manual closing of a position
# (ADR-strumenti-mcp-per-conti-operazioni-fonti-e-chiusura).
ACCOUNT_STATE_AND_LEDGER_TOOLS = {"read_account_state", "list_flow_operations", "list_sources", "close_position"}
SOURCES_TOOL = "list_sources"
# The trials of the flows on the past, on the use cases of the API (R4.2.1, ADR coda-delle-prove-nel-worker).
TRIAL_TOOLS = {
    "estimate_flow_trial",
    "start_flow_trial",
    "list_trials",
    "read_trial",
    "list_trial_cycles",
    "cancel_trial",
    "delete_trial",
    # The cutoff the user declares for a model (R4.2.5, ADR cutoff-dei-modelli-per-le-prove).
    "set_model_cutoff",
}
# What the API says of the configuration of an adapter of a source, which the tool leaves out: its fields, whether each
# is hidden, and their number through whether the user gave them.
CONFIGURATION_PROPERTIES = {"configuration_fields", "configured", "secret", "fields"}
CURSOR_MODULE = "application/flows/operations_cursor.py"
CURSOR_ERROR = "OperationsCursorInvalidError"
REGISTRATION_COMMAND = "RegisterAccountCommand"
REGISTRATION_FIELDS = ("name", "exchange", "credentials", "expires_on", "virtual_balance")
A_REGISTRATION_WITHOUT_CREDENTIALS = "command = RegisterAccountCommand(name, exchange, {}, None, virtual_balance)"
REGISTRATIONS_WITH_CREDENTIALS = [
    "command = RegisterAccountCommand(name, exchange, credentials, None, virtual_balance)",
    'command = RegisterAccountCommand(name, exchange, {"secret_key": secret}, None, virtual_balance)',
    "command = RegisterAccountCommand(name, exchange, {}, expires_on, virtual_balance)",
    "command = RegisterAccountCommand(name, exchange, credentials={}, virtual_balance=virtual_balance)",
    "command = RegisterAccountCommand(*arguments)",
]
A_TOOL_ON_CREDENTIALS = Tool(
    name="register_account_credentials",
    description="Registra le chiavi API di un conto",
    input_schema={"type": "object", "properties": {"account_id": {"type": "string"}, "api_key": {"type": "string"}}},
)
A_TOOL_ON_FLOWS = Tool(
    name="get_flow",
    description="Il dettaglio di un flusso",
    input_schema={"type": "object", "properties": {"flow_id": {"type": "string"}}},
)


def _imported_libraries(module: SourceModule) -> set[str]:
    imported: set[str] = set()
    for node in ast.walk(module.tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        if isinstance(node, ast.ImportFrom) and node.module and not node.level:
            imported.add(node.module.split(".")[0])
    return imported


def test_adr_server_mcp_the_library_belongs_to_the_folder_of_the_server_alone() -> None:
    owners = [folder for folder, libraries in TECHNOLOGY_LIBRARIES.items() if LIBRARY in libraries]

    assert owners == [LIBRARY_FOLDER]


def test_adr_server_mcp_only_the_folder_of_the_server_imports_the_library() -> None:
    importers = sorted(module.path for module in source_modules(SOURCE_ROOT) if LIBRARY in _imported_libraries(module))

    assert importers
    assert all(path.startswith(f"{LIBRARY_FOLDER}/") for path in importers), importers


def test_adr_server_mcp_the_library_outside_its_folder_is_a_violation() -> None:
    module = SourceModule.parse("adapters/inbound/api/tools.py", "from mcp.server.mcpserver import MCPServer\n")

    assert [violation.rule for violation in violations_of(module)] == [Rule.LIBRARIES_IN_THEIR_FOLDER]


def test_adr_server_mcp_the_library_inside_its_folder_is_conforming() -> None:
    module = SourceModule.parse(f"{LIBRARY_FOLDER}/tools.py", "from mcp.server.mcpserver import MCPServer\n")

    assert [violation.rule for violation in violations_of(module)] == []


def test_adr_server_mcp_the_tools_are_the_readings_and_operations_on_the_flows() -> None:
    tools = McpSession(Platform()).tools_as("anna")

    assert {tool.name for tool in tools} == (
        TOOLS_OF_THE_ADR
        | NOTIFICATION_TOOLS
        | {ACCOUNT_TOOL, MARGIN_MODE_TOOL}
        | ACCOUNT_STATE_AND_LEDGER_TOOLS
        | TRIAL_TOOLS
    )


def test_adr_server_mcp_no_tool_speaks_of_credentials_keys_or_secrets() -> None:
    tools = McpSession(Platform()).tools_as("anna")

    assert credential_exposures(tools) == []


def test_adr_server_mcp_no_use_case_of_the_server_reaches_the_credentials() -> None:
    names = [field.name for field in fields(McpUseCases)]

    assert names
    assert [name for name in names if CREDENTIAL_WORDS.search(name)] == []


def test_adr_server_mcp_a_tool_on_credentials_is_found() -> None:
    assert credential_exposures([A_TOOL_ON_CREDENTIALS]) == [
        ("register_account_credentials", "register_account_credentials"),
        ("register_account_credentials", "Registra le chiavi API di un conto"),
        ("register_account_credentials", "api_key"),
    ]


def test_adr_server_mcp_a_tool_on_flows_is_not_found() -> None:
    assert credential_exposures([A_TOOL_ON_FLOWS]) == []


def registrations_with_credentials(module: SourceModule) -> list[int]:
    """The lines where the module builds the command of the registration with anything but an empty map of credentials
    and no expiry, both given by position so that what is given is read here."""
    return [
        node.lineno
        for node in ast.walk(module.tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == REGISTRATION_COMMAND
        and not _without_credentials(node)
    ]


def _without_credentials(call: ast.Call) -> bool:
    if len(call.args) != len(REGISTRATION_FIELDS) or call.keywords:
        return False
    given = dict(zip(REGISTRATION_FIELDS, call.args, strict=True))
    credentials, expires_on = given["credentials"], given["expires_on"]
    return (
        isinstance(credentials, ast.Dict)
        and not credentials.keys
        and isinstance(expires_on, ast.Constant)
        and expires_on.value is None
    )


def test_adr_strumento_mcp_per_il_conto_simulato_the_tool_takes_a_name_an_exchange_and_a_virtual_balance() -> None:
    [tool] = [tool for tool in McpSession(Platform()).tools_as("anna") if tool.name == ACCOUNT_TOOL]

    assert set(tool.input_schema["properties"]) == {"name", "exchange", "virtual_balance"}


def test_adr_strumento_mcp_per_il_conto_simulato_the_server_registers_accounts_without_credentials() -> None:
    builders = {
        module.path: registrations_with_credentials(module)
        for module in source_modules(SOURCE_ROOT)
        if module.path.startswith(f"{LIBRARY_FOLDER}/") and REGISTRATION_COMMAND in module.text
    }

    assert builders == {ACCOUNT_TOOLS_MODULE: []}


@pytest.mark.parametrize("source", REGISTRATIONS_WITH_CREDENTIALS)
def test_adr_strumento_mcp_per_il_conto_simulato_a_registration_with_credentials_is_found(source: str) -> None:
    assert registrations_with_credentials(SourceModule.parse(ACCOUNT_TOOLS_MODULE, source)) == [1]


def test_adr_strumento_mcp_per_il_conto_simulato_a_registration_without_credentials_is_conforming() -> None:
    module = SourceModule.parse(ACCOUNT_TOOLS_MODULE, A_REGISTRATION_WITHOUT_CREDENTIALS)

    assert registrations_with_credentials(module) == []


def test_adr_strumenti_mcp_per_conti_operazioni_fonti_e_chiusura_the_new_tools_are_served() -> None:
    tools = {tool.name for tool in McpSession(Platform()).tools_as("anna")}

    assert tools >= ACCOUNT_STATE_AND_LEDGER_TOOLS


def configuration_properties(schema: dict[str, object] | None) -> list[str]:
    return sorted(set(schema_names(schema)) & CONFIGURATION_PROPERTIES)


def test_adr_strumenti_mcp_per_conti_operazioni_fonti_e_chiusura_the_sources_hide_configuration() -> None:
    platform = Platform()
    paid = FakeSentimentAdapter("LunarCrush", configuration_fields=(API_KEY,))
    platform.source_systems = replace(platform.source_systems, sentiments=(paid,))
    session = McpSession(platform)
    [tool] = [tool for tool in session.tools_as("anna") if tool.name == SOURCES_TOOL]

    answer = json.dumps(body_of(session.call_as("anna", SOURCES_TOOL)))

    assert configuration_properties(tool.output_schema) == []
    assert "LunarCrush" in answer
    assert [word for word in (API_KEY.name, API_KEY.label, "configuration_fields") if word in answer] == []


def test_adr_strumenti_mcp_per_conti_operazioni_fonti_e_chiusura_exposed_configuration_is_found() -> None:
    adapter: dict[str, object] = {
        "properties": {"name": {}, "configuration_fields": {"items": {"properties": {"secret": {}}}}}
    }

    assert configuration_properties({"$defs": {"Adapter": adapter}}) == ["configuration_fields", "secret"]


def test_adr_strumenti_mcp_per_conti_operazioni_fonti_e_chiusura_no_tool_opens_a_position_by_hand() -> None:
    tools = McpSession(Platform()).tools_as("anna")

    assert [tool.name for tool in tools if "position" in tool.name and tool.name != "close_position"] == [
        "list_closed_positions"
    ]


def test_adr_strumenti_mcp_per_conti_operazioni_fonti_e_chiusura_the_page_reference_has_one_form() -> None:
    """The text of the reference of a page of operations is written and read in the application level alone: the API
    and the MCP server use it, neither repeats it."""
    readers = sorted(module.path for module in source_modules(SOURCE_ROOT) if f"raise {CURSOR_ERROR}" in module.text)
    users = {
        module.path.split("/")[2]
        for module in source_modules(SOURCE_ROOT)
        if module.path.startswith("adapters/inbound/") and "operations_cursor import" in module.text
    }

    assert readers == [CURSOR_MODULE]
    assert users == {"api", "mcp"}


REPOSITORY = Path(__file__).resolve().parents[2]
MCP_SERVICE = re.compile(r"^  mcp:\n(?P<body>(?:    .*\n|\n)+)", re.MULTILINE)
COMMAND = '["autotrading.bootstrap:create_mcp_application", "--factory", "--host", "0.0.0.0", "--port", "8000"'
LOCAL_PORT = '      - "127.0.0.1:8090:8000"'
HEALTH = "http://127.0.0.1:8000/health"
# ADR-stato-del-proxy-oauth-cifrato-su-un-volume: the key of the authorization server from its secret file, its state on
# a volume of its own; ADR-server-di-autorizzazione-mcp-con-il-proxy-oauth-di-fastmcp: the client of the directory.
AUTHORIZATION_KEY_NAME = "mcp_authorization_key"
AUTHORIZATION_KEY_FILE = f"      MCP_AUTHORIZATION_KEY_FILE: /run/secrets/{AUTHORIZATION_KEY_NAME}\n"
STATE_DIRECTORY = "/var/lib/autotrading/mcp-authorization"
STATE_VOLUME = f"      - mcp-authorization:{STATE_DIRECTORY}\n"
CLIENT_ID = "      MCP_CLIENT_ID: ${MCP_CLIENT_ID:-}\n"


def mcp_service(compose: str) -> str:
    match = MCP_SERVICE.search(compose)
    return match["body"] if match else ""


def service_violations(service: str) -> list[str]:
    """The broken rules of the mcp service of the compose."""
    found = []
    if "    image: ${API_IMAGE:-}\n" not in service or COMMAND not in service:
        found.append("il server MCP gira dall'immagine di api con create_mcp_application")
    if "    read_only: true\n" not in service:
        found.append("il container del server MCP gira in sola lettura")
    if re.search(r"credentials_private_key|CREDENTIALS_PRIVATE_KEY", service):
        found.append("la chiave privata delle credenziali resta al worker")
    if re.findall(r"^      - \".*\"$", service, re.MULTILINE) != [LOCAL_PORT]:
        found.append("il server MCP ascolta solo sull'interfaccia locale, porta 8090")
    if HEALTH not in service:
        found.append(f"il compose attende la salute del server MCP su {HEALTH}")
    if "MCP_PUBLIC_URL: ${MCP_PUBLIC_URL:-}" not in service:
        found.append("il server MCP riceve il suo indirizzo pubblico")
    if CLIENT_ID not in service:
        found.append("il server MCP riceve il client della directory con cui fa il login")
    if AUTHORIZATION_KEY_FILE not in service or f"      - {AUTHORIZATION_KEY_NAME}\n" not in service:
        found.append("la chiave del server di autorizzazione arriva dal suo file segreto")
    if STATE_VOLUME not in service or f"      MCP_AUTHORIZATION_DIRECTORY: {STATE_DIRECTORY}\n" not in service:
        found.append("lo stato del server di autorizzazione sta sul suo volume")
    return found


CONFORMING_SERVICE = f"""    image: ${{API_IMAGE:-}}
    command: {COMMAND}]
    environment:
      MCP_PUBLIC_URL: ${{MCP_PUBLIC_URL:-}}
{CLIENT_ID}{AUTHORIZATION_KEY_FILE}      MCP_AUTHORIZATION_DIRECTORY: {STATE_DIRECTORY}
      CREDENTIALS_PUBLIC_KEY_FILE: /run/secrets/credentials_public_key
    secrets:
      - {AUTHORIZATION_KEY_NAME}
    read_only: true
    volumes:
{STATE_VOLUME}    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('{HEALTH}')"]
    ports:
{LOCAL_PORT}
"""
VIOLATING_SERVICES = [
    CONFORMING_SERVICE.replace("create_mcp_application", "create_application"),
    CONFORMING_SERVICE.replace("read_only: true", "read_only: false"),
    CONFORMING_SERVICE.replace(
        f"      - {AUTHORIZATION_KEY_NAME}\n", f"      - {AUTHORIZATION_KEY_NAME}\n      - credentials_private_key_v1\n"
    ),
    CONFORMING_SERVICE.replace("127.0.0.1:8090:8000", "8090:8000"),
    CONFORMING_SERVICE.replace("/health", "/"),
    CONFORMING_SERVICE.replace("MCP_PUBLIC_URL: ${MCP_PUBLIC_URL:-}", "MCP_PUBLIC_URL: https://x/mcp"),
    CONFORMING_SERVICE.replace(CLIENT_ID, ""),
    CONFORMING_SERVICE.replace(AUTHORIZATION_KEY_FILE, "      MCP_AUTHORIZATION_KEY: chiave\n"),
    CONFORMING_SERVICE.replace(f"      - {AUTHORIZATION_KEY_NAME}\n", ""),
    CONFORMING_SERVICE.replace(STATE_VOLUME, ""),
]


@pytest.mark.parametrize("service", VIOLATING_SERVICES)
def test_adr_server_mcp_each_rule_of_the_container_catches_its_violation(service: str) -> None:
    assert len(service_violations(service)) == 1


def test_adr_server_mcp_a_conforming_container_breaks_no_rule() -> None:
    assert service_violations(CONFORMING_SERVICE) == []


def test_adr_server_mcp_the_compose_runs_the_server_in_its_own_container() -> None:
    compose = (REPOSITORY / "deploy" / "compose.yaml").read_text(encoding="utf-8")

    assert mcp_service(compose)
    assert service_violations(mcp_service(compose)) == []


TAILSCALE_ENTRY = re.compile(r"\b(?:serve|funnel) --[^\n]*")
FUNNELS = (
    "funnel --bg --https=443 http://127.0.0.1:8000",
    "funnel --bg --https=443 --set-path=/dashboard http://127.0.0.1:8080/dashboard",
    "funnel --bg --https=443 --set-path=/mcp http://127.0.0.1:8090/mcp",
    "funnel --bg --https=443 --set-path=/.well-known/oauth-protected-resource/mcp "
    "http://127.0.0.1:8090/.well-known/oauth-protected-resource/mcp",
    # The metadata of the authorization server (ADR-server-di-autorizzazione-mcp-con-il-proxy-oauth-di-fastmcp).
    "funnel --bg --https=443 --set-path=/.well-known/oauth-authorization-server/mcp "
    "http://127.0.0.1:8090/.well-known/oauth-authorization-server/mcp",
)


def exposure_violations(text: str) -> list[str]:
    """ADR-installazioni-raggiungibili-da-internet-con-tailscale-funnel: the broken rules of the Tailscale entries."""
    entries = [" ".join(entry.split()) for entry in TAILSCALE_ENTRY.findall(text)]
    found = []
    if [funnel for funnel in FUNNELS if funnel not in entries]:
        found.append("API, dashboard, server MCP e metadati sono su Funnel, porta 443")
    if [entry for entry in entries if entry.startswith("serve")]:
        found.append("nessun ingresso resta solo su Serve")
    if [entry for entry in entries if "--https=443 " not in entry]:
        found.append("nessun ingresso usa una porta diversa dalla 443")
    return found


CONFORMING_ENTRIES = "".join(f"tailscale {funnel}\n" for funnel in FUNNELS)
VIOLATING_ENTRIES = [
    CONFORMING_ENTRIES.replace(f"tailscale {FUNNELS[2]}\n", ""),
    CONFORMING_ENTRIES + "tailscale serve --bg --https=443 --set-path=/x http://127.0.0.1:9000/x\n",
    CONFORMING_ENTRIES + "tailscale funnel --bg --https=8443 --set-path=/x http://127.0.0.1:9000/x\n",
]


@pytest.mark.parametrize("entries", VIOLATING_ENTRIES)
def test_adr_installazioni_raggiungibili_da_internet_each_rule_catches_its_violation(entries: str) -> None:
    assert len(exposure_violations(entries)) == 1


def test_adr_installazioni_raggiungibili_da_internet_conforming_entries_break_no_rule() -> None:
    assert exposure_violations(CONFORMING_ENTRIES) == []


@pytest.mark.parametrize("path", ["deploy/cloud-init.yaml", "deploy/configure-serve.sh"])
def test_adr_installazioni_raggiungibili_da_internet_the_entries_are_published_on_funnel(path: str) -> None:
    assert exposure_violations((REPOSITORY / path).read_text(encoding="utf-8")) == []


def policy() -> dict[str, list[dict[str, list[str]]]]:
    text = (REPOSITORY / "deploy" / "tailscale" / "policy.hujson").read_text(encoding="utf-8")
    without_comments = re.sub(r"^\s*//.*$", "", text, flags=re.MULTILINE)
    loaded: dict[str, list[dict[str, list[str]]]] = json.loads(re.sub(r",(\s*[}\]])", r"\1", without_comments))
    return loaded


def test_adr_installazioni_raggiungibili_da_internet_the_tailnet_allows_funnel_on_the_installations() -> None:
    installations = {"tag:autotrading-dev", "tag:autotrading-prod"}
    funnels = [attribute for attribute in policy()["nodeAttrs"] if "funnel" in attribute["attr"]]

    assert installations <= {target for attribute in funnels for target in attribute["target"]}


# ADR-server-di-autorizzazione-mcp-con-il-proxy-oauth-di-fastmcp: FastMCP and the store of its state live in the folder
# of the server alone; every OAuth proxy keeps the consent page on and verifies the token of the directory behind each
# token it issues through the verifier of the tenant, which receives the AccessTokenVerifierPort.
AUTHORIZATION_LIBRARIES = ("fastmcp", "key_value")
AUTHORIZATION_MODULE = f"{LIBRARY_FOLDER}/authorization.py"
PROXY = "OAuthProxy"
TENANT_VERIFIER = "TenantTokenVerifier"
# ADR-stato-del-proxy-oauth-cifrato-su-un-volume: every store of the state of the proxy is wrapped by the cipher, and
# the key is read from its file alone.
CIPHER = "FernetEncryptionWrapper"
STORAGE = "client_storage"
AUTHORIZATION_KEY = "AUTHORIZATION_KEY"
KEY_FROM_FILE = "secret"
CONFIGURATION_MODULE = f"{LIBRARY_FOLDER}/configuration.py"


@pytest.mark.parametrize("library", AUTHORIZATION_LIBRARIES)
def test_adr_server_di_autorizzazione_mcp_the_library_belongs_to_the_folder_of_the_server_alone(library: str) -> None:
    owners = [folder for folder, libraries in TECHNOLOGY_LIBRARIES.items() if library in libraries]

    assert owners == [LIBRARY_FOLDER]


@pytest.mark.parametrize("library", AUTHORIZATION_LIBRARIES)
def test_adr_server_di_autorizzazione_mcp_only_the_folder_of_the_server_imports_the_library(library: str) -> None:
    importers = sorted(module.path for module in source_modules(SOURCE_ROOT) if library in _imported_libraries(module))

    assert importers
    assert all(path.startswith(f"{LIBRARY_FOLDER}/") for path in importers), importers


@pytest.mark.parametrize("library", AUTHORIZATION_LIBRARIES)
def test_adr_server_di_autorizzazione_mcp_the_library_outside_its_folder_is_a_violation(library: str) -> None:
    module = SourceModule.parse("adapters/inbound/api/authorization.py", f"import {library}\n")

    assert [violation.rule for violation in violations_of(module)] == [Rule.LIBRARIES_IN_THEIR_FOLDER]


def _calls_of(module: SourceModule, name: str) -> list[ast.Call]:
    return [
        node
        for node in ast.walk(module.tree)
        if isinstance(node, ast.Call)
        and (
            (isinstance(node.func, ast.Name) and node.func.id == name)
            or (isinstance(node.func, ast.Attribute) and node.func.attr == name)
        )
    ]


def _annotations_of(module: SourceModule) -> dict[str, str]:
    """The annotation of every parameter of the functions of the module, by the name of the parameter."""
    return {
        argument.arg: ast.unparse(argument.annotation)
        for node in ast.walk(module.tree)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        for argument in node.args.args + node.args.kwonlyargs
        if argument.annotation is not None
    }


def proxy_violations(module: SourceModule) -> list[str]:
    """The broken rules of every OAuth proxy the module builds."""
    annotations = _annotations_of(module)
    found = []
    for call in _calls_of(module, PROXY):
        given = {keyword.arg: keyword.value for keyword in call.keywords}
        consent = given.get("require_authorization_consent")
        if not (isinstance(consent, ast.Constant) and consent.value is True):
            found.append(f"{module.path}:{call.lineno} la pagina di consenso è sempre attiva")
        verifier = given.get("token_verifier")
        if not (isinstance(verifier, ast.Name) and annotations.get(verifier.id) == TENANT_VERIFIER):
            found.append(f"{module.path}:{call.lineno} il token a monte passa dal verificatore del tenant")
        if STORAGE not in given:
            found.append(f"{module.path}:{call.lineno} lo stato del proxy è quello cifrato della composition")
    return found


def unencrypted_stores(module: SourceModule) -> list[int]:
    """The lines where the module builds a store of the library of the state that the cipher does not wrap, directly or
    through the name it is given."""
    wrapped = [call.args[0] for call in _calls_of(module, CIPHER) if call.args]
    wrapped_names = {argument.id for argument in wrapped if isinstance(argument, ast.Name)}
    return [
        node.lineno
        for node in ast.walk(module.tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id.endswith("Store")
        and not any(node is argument for argument in wrapped)
        and not _named_and_wrapped(module, node, wrapped_names)
    ]


def _named_and_wrapped(module: SourceModule, store: ast.Call, wrapped_names: set[str]) -> bool:
    names = [
        target.id
        for node in ast.walk(module.tree)
        if isinstance(node, ast.Assign) and node.value is store
        for target in node.targets
        if isinstance(target, ast.Name)
    ]
    return bool(names) and all(name in wrapped_names for name in names)


def key_reads(module: SourceModule) -> list[str]:
    """How the module reads the key of the authorization server: the method of the source given its name."""
    return [
        node.func.attr
        for node in ast.walk(module.tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and any(isinstance(argument, ast.Name) and argument.id == AUTHORIZATION_KEY for argument in node.args)
    ]


CONFORMING_PROXY = f"""def authorization_server_of(verifier: {TENANT_VERIFIER}, state: AsyncKeyValue) -> OAuthProxy:
    return OAuthProxy(token_verifier=verifier, client_storage=state, require_authorization_consent=True)
"""
VIOLATING_PROXIES = [
    CONFORMING_PROXY.replace("require_authorization_consent=True", "require_authorization_consent=False"),
    CONFORMING_PROXY.replace(", require_authorization_consent=True", ""),
    CONFORMING_PROXY.replace("require_authorization_consent=True", 'require_authorization_consent="external"'),
    CONFORMING_PROXY.replace(f"verifier: {TENANT_VERIFIER}", "verifier: JWTVerifier"),
    CONFORMING_PROXY.replace("token_verifier=verifier", "token_verifier=JWTVerifier()"),
    CONFORMING_PROXY.replace("client_storage=state, ", ""),
]


@pytest.mark.parametrize("source", VIOLATING_PROXIES)
def test_adr_server_di_autorizzazione_mcp_each_rule_of_the_proxy_catches_its_violation(source: str) -> None:
    assert len(proxy_violations(SourceModule.parse(AUTHORIZATION_MODULE, source))) == 1


def test_adr_server_di_autorizzazione_mcp_a_conforming_proxy_breaks_no_rule() -> None:
    assert proxy_violations(SourceModule.parse(AUTHORIZATION_MODULE, CONFORMING_PROXY)) == []


def test_adr_server_di_autorizzazione_mcp_every_proxy_keeps_the_consent_and_the_verifier_of_the_tenant() -> None:
    builders = {
        module.path: proxy_violations(module) for module in source_modules(SOURCE_ROOT) if _calls_of(module, PROXY)
    }

    assert builders == {AUTHORIZATION_MODULE: []}


def test_adr_server_di_autorizzazione_mcp_the_verifier_of_the_tenant_verifies_through_the_port() -> None:
    assert inspect.signature(TenantTokenVerifier).parameters["verifier"].annotation is AccessTokenVerifierPort


CONFORMING_STATE = f"""def encrypted_state(directory: Path, key: str) -> AsyncKeyValue:
    files = FileTreeStore(data_directory=directory)
    return {CIPHER}(files, source_material=key)
"""
VIOLATING_STATES = [
    CONFORMING_STATE.replace(f"return {CIPHER}(files, source_material=key)", "return files"),
    CONFORMING_STATE + "\n\ndef memory_state() -> AsyncKeyValue:\n    return MemoryStore()\n",
    CONFORMING_STATE.replace(f"{CIPHER}(files", f"{CIPHER}(FileTreeStore(data_directory=directory)"),
]


@pytest.mark.parametrize("source", VIOLATING_STATES)
def test_adr_stato_del_proxy_oauth_cifrato_each_unencrypted_store_is_found(source: str) -> None:
    assert len(unencrypted_stores(SourceModule.parse(AUTHORIZATION_MODULE, source))) == 1


def test_adr_stato_del_proxy_oauth_cifrato_an_encrypted_store_is_conforming() -> None:
    assert unencrypted_stores(SourceModule.parse(AUTHORIZATION_MODULE, CONFORMING_STATE)) == []


def test_adr_stato_del_proxy_oauth_cifrato_the_state_of_the_proxy_passes_through_the_cipher() -> None:
    stores = {
        module.path: unencrypted_stores(module)
        for module in source_modules(SOURCE_ROOT)
        if module.path.startswith(f"{LIBRARY_FOLDER}/") and "Store(" in module.text
    }

    assert stores == {AUTHORIZATION_MODULE: []}


@pytest.mark.parametrize(
    ("source", "reads"),
    [
        (f"key = source.{KEY_FROM_FILE}({AUTHORIZATION_KEY})\n", [KEY_FROM_FILE]),
        (f"key = source.value({AUTHORIZATION_KEY})\n", ["value"]),
        (f"key = source.optional({AUTHORIZATION_KEY})\n", ["optional"]),
    ],
)
def test_adr_stato_del_proxy_oauth_cifrato_each_read_of_the_key_is_found(source: str, reads: list[str]) -> None:
    assert key_reads(SourceModule.parse(CONFIGURATION_MODULE, source)) == reads


def test_adr_stato_del_proxy_oauth_cifrato_the_key_arrives_from_its_file_alone() -> None:
    reads = {
        module.path: key_reads(module)
        for module in source_modules(SOURCE_ROOT)
        if module.path.startswith(f"{LIBRARY_FOLDER}/") and key_reads(module)
    }

    assert reads == {CONFIGURATION_MODULE: [KEY_FROM_FILE]}


PREPARATION = REPOSITORY / "deploy" / "prepare-installation.sh"
GENERATION = re.compile(
    rf"head -c (?P<length>\d+) > /secrets/{AUTHORIZATION_KEY_NAME}\s*\\?\s*"
    rf"&& chown 65532:65532 /secrets/{AUTHORIZATION_KEY_NAME} && chmod 0400 /secrets/{AUTHORIZATION_KEY_NAME}"
)


def test_adr_stato_del_proxy_oauth_cifrato_the_machine_generates_the_key_for_the_image_user_alone() -> None:
    """ADR 0015: the key is generated on the machine, as long as the configuration requires, readable by the user of
    the image alone, and never replaced by a release."""
    script = PREPARATION.read_text(encoding="utf-8")
    generation = GENERATION.search(script)

    assert generation, "prepare-installation.sh genera la chiave del server di autorizzazione MCP"
    assert int(generation["length"]) >= SHORTEST_AUTHORIZATION_KEY
    assert f"[ ! -s secrets/{AUTHORIZATION_KEY_NAME} ]" in script


def test_adr_stato_del_proxy_oauth_cifrato_the_compose_declares_the_secret_and_the_volume() -> None:
    compose = (REPOSITORY / "deploy" / "compose.yaml").read_text(encoding="utf-8")
    declarations = compose.split("\nsecrets:\n", 1)[1]

    assert f"  {AUTHORIZATION_KEY_NAME}:\n    file: ./secrets/{AUTHORIZATION_KEY_NAME}\n" in declarations
    assert "\n  mcp-authorization:\n" in declarations.split("\nvolumes:\n", 1)[1] + "\n"


def test_adr_stato_del_proxy_oauth_cifrato_the_image_gives_the_volume_to_its_user() -> None:
    """A new volume takes the owner of the directory of the image it is mounted on: the image user (65532) writes the
    state on a container that is read only for the rest."""
    dockerfile = (REPOSITORY / "Dockerfile").read_text(encoding="utf-8")

    assert f"RUN install -d -m 700 {STATE_DIRECTORY}\n" in dockerfile
    assert "COPY --from=build --chown=65532:65532 /var/lib/autotrading /var/lib/autotrading\n" in dockerfile
