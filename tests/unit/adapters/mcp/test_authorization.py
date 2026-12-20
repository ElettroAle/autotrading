"""The state of the authorization server of the MCP server, encrypted in the files of its directory (ADR
stato-del-proxy-oauth-cifrato-su-un-volume).
"""

import asyncio
from pathlib import Path

from autotrading.adapters.inbound.mcp.authorization import encrypted_state

KEY = "k" * 48
ANOTHER_KEY = "z" * 48
COLLECTION = "mcp-oauth-proxy-clients"
REGISTRATION = {"client_id": "a-client", "redirect_uris": ["http://localhost:33418/callback"]}


def test_the_state_written_with_the_key_is_read_with_the_same_key(tmp_path: Path) -> None:
    async def written_then_read() -> dict[str, object] | None:
        await encrypted_state(tmp_path, KEY).put("a-client", REGISTRATION, collection=COLLECTION)
        return await encrypted_state(tmp_path, KEY).get("a-client", collection=COLLECTION)

    assert asyncio.run(written_then_read()) == REGISTRATION


def test_a_state_another_key_wrote_reads_as_missing(tmp_path: Path) -> None:
    async def written_then_read_with_another_key() -> dict[str, object] | None:
        await encrypted_state(tmp_path, KEY).put("a-client", REGISTRATION, collection=COLLECTION)
        return await encrypted_state(tmp_path, ANOTHER_KEY).get("a-client", collection=COLLECTION)

    assert asyncio.run(written_then_read_with_another_key()) is None
