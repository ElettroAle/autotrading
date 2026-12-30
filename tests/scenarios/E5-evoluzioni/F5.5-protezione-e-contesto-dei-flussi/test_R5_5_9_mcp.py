"""The scenarios of R5.5.9 that the MCP server realizes; the steps are shared by every file of the requirement."""

from pytest_bdd import scenarios

from tests.support.steps_r5_5_9 import *  # noqa: F403 - the steps of R5.5.9, shared by its files

scenarios(
    "E5-evoluzioni/F5.5-protezione-e-contesto-dei-flussi/R5.5.9-volatilita-nella-fonte-indicatori/mcp/R5.5.9-volatilita-nella-fonte-indicatori.feature"
)
