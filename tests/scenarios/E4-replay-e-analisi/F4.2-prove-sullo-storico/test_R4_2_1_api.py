"""The scenarios of R4.2.1 that the API of the tenant realizes, on the fake adapters and the past market of the test."""

from pytest_bdd import scenarios

from tests.support.discretionary_trial_steps import *  # noqa: F403
from tests.support.trial_steps import *  # noqa: F403

scenarios(
    "E4-replay-e-analisi/F4.2-prove-sullo-storico/R4.2.1-motore-delle-prove/api/R4.2.1-motore-delle-prove.feature"
)
