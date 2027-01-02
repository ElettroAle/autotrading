"""The scenarios of R4.2.3 of the worker queue, on the fake adapters and the past market of the test."""

from pytest_bdd import scenarios

from tests.support.trial_steps import *  # noqa: F403

scenarios(
    "E4-replay-e-analisi/F4.2-prove-sullo-storico/R4.2.3-esecuzione-simulata/worker/R4.2.3-esecuzione-simulata.feature"
)
