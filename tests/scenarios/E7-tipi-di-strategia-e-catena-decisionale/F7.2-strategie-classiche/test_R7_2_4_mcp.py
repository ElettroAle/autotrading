"""The scenarios of R7.2.4 that the mcp realizes; the steps are shared by every file of the requirement."""

from pytest_bdd import scenarios

from tests.support.steps_r7_2_4 import *  # noqa: F403 - the steps of R7.2.4, shared by its files

scenarios(
    "E7-tipi-di-strategia-e-catena-decisionale/F7.2-strategie-classiche/R7.2.4-universo-automatico-degli-asset-per-volume/mcp/R7.2.4-universo-automatico-degli-asset-per-volume.feature"
)
