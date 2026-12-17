"""The scenarios of R1.5.6 that the worker realizes; the steps are shared by every file of the requirement."""

from pytest_bdd import scenarios

from tests.support.steps_r1_5_6 import *  # noqa: F403 - the steps of R1.5.6, shared by its files

scenarios("E1-flussi-autonomi/F1.5-rischio-ed-esecuzione/R1.5.6-ordini-a-limite/worker/R1.5.6-ordini-a-limite.feature")
