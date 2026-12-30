"""The scenarios of R7.2.7 that the MCP tools realize."""

from pytest_bdd import scenarios

from tests.support.steps_r7_2_7 import *  # noqa: F403 - the steps of R7.2.7, shared by its files

scenarios(
    "E7-tipi-di-strategia-e-catena-decisionale/F7.2-strategie-classiche/R7.2.7-bassa-volatilita/mcp/R7.2.7-bassa-volatilita.feature"
)
