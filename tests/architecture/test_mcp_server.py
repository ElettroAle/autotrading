"""ADR-server-mcp-in-un-container-proprio-con-accesso-entra: the library `mcp` lives in the inbound folder of the MCP
server alone; no tool reads, records,
rotates or removes the credentials of accounts, sources or AI providers, nor shows keys or secrets.
"""

import ast
import json
import re
from dataclasses import fields, replace
from pathlib import Path

import pytest
from mcp.types import Tool

from autotrading.adapters.inbound.mcp.use_cases import McpUseCases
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
# it (.claude/rules/tech-mcp.md): the memory of the flow (R5.3.4).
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
}
# The only tool besides the readings and operations on the flows (ADR-strumento-mcp-per-la-notifica-di-un-agente).
NOTIFICATION_TOOLS = {"send_notification"}
# The tool that opens a simulated account, on the registration of the API (ADR-strumento-mcp-per-il-conto-simulato).
ACCOUNT_TOOL = "create_simulated_account"
ACCOUNT_TOOLS_MODULE = f"{LIBRARY_FOLDER}/account_tools.py"
# The live state of an account, the ledger of a flow, the sources a flow may have and the manual closing of a position
# (ADR-strumenti-mcp-per-conti-operazioni-fonti-e-chiusura).
ACCOUNT_STATE_AND_LEDGER_TOOLS = {"read_account_state", "list_flow_operations", "list_sources", "close_position"}
SOURCES_TOOL = "list_sources"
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
        TOOLS_OF_THE_ADR | NOTIFICATION_TOOLS | {ACCOUNT_TOOL} | ACCOUNT_STATE_AND_LEDGER_TOOLS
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
FUNNELS = (
    "funnel --bg --https=8443 --set-path=/mcp http://127.0.0.1:8090/mcp",
    "funnel --bg --https=8443 --set-path=/.well-known/oauth-protected-resource/mcp "
    "http://127.0.0.1:8090/.well-known/oauth-protected-resource/mcp",
)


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
    return found


CONFORMING_SERVICE = f"""    image: ${{API_IMAGE:-}}
    command: {COMMAND}]
    environment:
      MCP_PUBLIC_URL: ${{MCP_PUBLIC_URL:-}}
      CREDENTIALS_PUBLIC_KEY_FILE: /run/secrets/credentials_public_key
    read_only: true
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('{HEALTH}')"]
    ports:
{LOCAL_PORT}
"""
VIOLATING_SERVICES = [
    CONFORMING_SERVICE.replace("create_mcp_application", "create_application"),
    CONFORMING_SERVICE.replace("read_only: true", "read_only: false"),
    CONFORMING_SERVICE + "    secrets:\n      - credentials_private_key_v1\n",
    CONFORMING_SERVICE.replace("127.0.0.1:8090:8000", "8090:8000"),
    CONFORMING_SERVICE.replace("/health", "/"),
    CONFORMING_SERVICE.replace("MCP_PUBLIC_URL: ${MCP_PUBLIC_URL:-}", "MCP_PUBLIC_URL: https://x/mcp"),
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


def exposure_violations(text: str) -> list[str]:
    """ADR server-mcp-raggiungibile-da-internet-con-tailscale-funnel: the broken rules of the entries of Tailscale."""
    entries = [" ".join(entry.split()) for entry in TAILSCALE_ENTRY.findall(text)]
    found = []
    if [funnel for funnel in FUNNELS if funnel not in entries]:
        found.append("il server MCP e i suoi metadati sono su Funnel, porta 8443")
    if [entry for entry in entries if entry.startswith("funnel") and entry not in FUNNELS]:
        found.append("solo il server MCP e i suoi metadati vanno su Funnel")
    if [entry for entry in entries if entry.startswith("serve") and "127.0.0.1:8090" in entry]:
        found.append("il server MCP non resta sulla porta 443 di Serve")
    return found


CONFORMING_ENTRIES = """tailscale serve --bg --https=443 http://127.0.0.1:8000
tailscale serve --bg --https=443 --set-path=/dashboard http://127.0.0.1:8080/dashboard
tailscale {}
tailscale {}
""".format(*FUNNELS)
VIOLATING_ENTRIES = [
    CONFORMING_ENTRIES.replace(f"tailscale {FUNNELS[1]}\n", ""),
    CONFORMING_ENTRIES.replace("serve --bg --https=443 http", "funnel --bg --https=443 http"),
    CONFORMING_ENTRIES + "tailscale serve --bg --https=443 --set-path=/mcp http://127.0.0.1:8090/mcp\n",
]


@pytest.mark.parametrize("entries", VIOLATING_ENTRIES)
def test_adr_server_mcp_raggiungibile_da_internet_each_rule_catches_its_violation(entries: str) -> None:
    assert len(exposure_violations(entries)) == 1


def test_adr_server_mcp_raggiungibile_da_internet_conforming_entries_break_no_rule() -> None:
    assert exposure_violations(CONFORMING_ENTRIES) == []


@pytest.mark.parametrize("path", ["deploy/cloud-init.yaml", "deploy/configure-serve.sh"])
def test_adr_server_mcp_raggiungibile_da_internet_only_the_server_goes_on_funnel(path: str) -> None:
    assert exposure_violations((REPOSITORY / path).read_text(encoding="utf-8")) == []


def test_adr_server_mcp_raggiungibile_da_internet_every_release_rewrites_the_whole_configuration() -> None:
    """The entry /mcp of port 443 of an installation created before stays until Serve is reset."""
    script = (REPOSITORY / "deploy" / "configure-serve.sh").read_text(encoding="utf-8")

    assert script.index("serve reset") < script.index("serve --bg")


def policy() -> dict[str, list[dict[str, list[str]]]]:
    text = (REPOSITORY / "deploy" / "tailscale" / "policy.hujson").read_text(encoding="utf-8")
    without_comments = re.sub(r"^\s*//.*$", "", text, flags=re.MULTILINE)
    loaded: dict[str, list[dict[str, list[str]]]] = json.loads(re.sub(r",(\s*[}\]])", r"\1", without_comments))
    return loaded


def test_adr_server_mcp_raggiungibile_da_internet_the_tailnet_allows_funnel_on_the_installations() -> None:
    installations = {"tag:autotrading-dev", "tag:autotrading-prod"}
    funnels = [attribute for attribute in policy()["nodeAttrs"] if "funnel" in attribute["attr"]]
    owner_ports = [grant["ip"] for grant in policy()["grants"] if grant["src"] == ["autogroup:member"]]

    assert installations <= {target for attribute in funnels for target in attribute["target"]}
    assert ["tcp:22", "tcp:443", "tcp:8443"] in owner_ports
