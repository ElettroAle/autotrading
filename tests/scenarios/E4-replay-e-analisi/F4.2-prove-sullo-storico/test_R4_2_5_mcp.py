"""The scenarios of R4.2.5 that the MCP server realizes, on the fake adapters and the past market of the test."""

from pytest_bdd import scenarios

from tests.support.discretionary_trial_steps import *  # noqa: F403
from tests.support.trial_steps import *  # noqa: F403

scenarios(
    "E4-replay-e-analisi/F4.2-prove-sullo-storico/R4.2.5-data-di-cutoff-dei-modelli/mcp/R4.2.5-data-di-cutoff-dei-modelli.feature"
)
