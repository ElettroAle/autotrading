"""The scenarios of R5.5.10 that the worker realizes."""

from pytest_bdd import scenarios

from tests.support.steps_r5_5_10 import *  # noqa: F403 - the steps of R5.5.10, shared by its files

scenarios(
    "E5-evoluzioni/F5.5-protezione-e-contesto-dei-flussi/R5.5.10-stop-predefinito-disattivabile/worker/R5.5.10-stop-predefinito-disattivabile.feature"
)
