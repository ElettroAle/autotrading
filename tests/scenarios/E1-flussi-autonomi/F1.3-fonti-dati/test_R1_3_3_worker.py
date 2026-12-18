from pytest_bdd import scenarios

# A cycle of a real flow on the bridges the worker uses (ADR 0042), with the market data of the exchange.
from tests.support.flow_cycle_steps import *  # noqa: F403
from tests.support.market_source_steps import *  # noqa: F403

# The market readings of an asset asked together (Bug 796).
from tests.support.parallel_market_reads_steps import *  # noqa: F403

# The candles of the market shared between the cycles that read them together (Bug 819).
from tests.support.shared_market_candles_steps import *  # noqa: F403

scenarios("E1-flussi-autonomi/F1.3-fonti-dati/R1.3.3-indicatori-tecnici/worker/R1.3.3-indicatori-tecnici.feature")
