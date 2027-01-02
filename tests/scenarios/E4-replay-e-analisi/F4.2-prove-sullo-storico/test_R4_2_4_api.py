"""The scenarios of R4.2.4 of the api, on the fake adapters and the past market of the test."""

from pytest_bdd import scenarios

from tests.support.trial_result_steps import *  # noqa: F403

scenarios(
    "E4-replay-e-analisi/F4.2-prove-sullo-storico/R4.2.4-risultati-delle-prove/api/R4.2.4-risultati-delle-prove.feature"
)
