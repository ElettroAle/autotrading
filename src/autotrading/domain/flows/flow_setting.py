from enum import StrEnum


class FlowSetting(StrEnum):
    """A setting of a flow, by the name the user gives it a value with: a refusal names the one it concerns (R2.3.3)."""

    NAME = "name"
    ACCOUNT = "account_id"
    ASSETS = "assets"
    UNIVERSE_SIZE = "asset_universe.size"
    UNIVERSE_VOLUME_DAYS = "asset_universe.volume_days"
    UNIVERSE_MINIMUM_AGE = "asset_universe.minimum_age_days"
    CYCLE_MINUTES = "cycle_minutes"
    CYCLE_START_TIME = "cycle_start_time"
    MODEL = "model"
    MODEL_PARAMETERS = "model_parameters"
    SOURCES = "sources"
    MAX_LEVERAGE = "max_leverage"
    MAX_MARGIN_EXPOSURE = "max_margin_exposure_percent"
    MAX_VALUE_EXPOSURE = "max_value_exposure_percent"
    MAX_TOTAL_MARGIN_EXPOSURE = "max_total_margin_exposure_percent"
    MAX_TOTAL_VALUE_EXPOSURE = "max_total_value_exposure_percent"
    ALLOCATED_CAPITAL = "allocated_capital"
    SYSTEM_PROMPT = "system_prompt"
    MAX_CONSECUTIVE_FAILURES = "max_consecutive_failures"
    MAX_DAILY_LOSS = "max_daily_loss_percent"
    MAX_DRAWDOWN = "max_drawdown_percent"
    OPENINGS_RESUME = "openings_resume"
    DEFAULT_STOP_LOSS = "default_stop_loss_percent"
    DEFAULT_TAKE_PROFIT = "default_take_profit_percent"
    MINIMUM_CONFIDENCE = "minimum_confidence"
    MEMORY_DECISIONS = "memory.decisions"
    MEMORY_DAYS = "memory.days"
    MEMORY_TEXT_LENGTH = "memory.text_length"
    TRAILING_STOP_DISTANCE = "trailing_stop.distance_percent"
    TRAILING_STOP_ACTIVATION = "trailing_stop.activation_percent"
    TRAILING_STOP_BREAKEVEN = "trailing_stop.breakeven_percent"
    MAX_CONSECUTIVE_LOSSES = "consecutive_loss_limit.max_consecutive_losses"
    LOSS_WINDOW_HOURS = "consecutive_loss_limit.loss_window_hours"
    BLOCK_MINUTES = "consecutive_loss_limit.block_minutes"
    LOSS_COUNT_SCOPE = "consecutive_loss_limit.count_scope"
    # A switch, never refused: it names the option in the documents that list the settings of a flow (R5.5.5).
    ACCOUNT_EXPOSURE_FOR_AGENT = "account_exposure_for_agent"
    # A switch, never refused, like the one before (R5.5.6).
    FEES_FOR_AGENT = "fees_for_agent"
    EXECUTION = "execution.mode"
    LIMIT_WAIT = "execution.limit_wait_minutes"
    # A switch, never refused, like the options of the agent context (R5.4.1).
    PARTIAL_CLOSE = "partial_close"
    # The kind of strategy, the classic strategy of the catalog and its parameters (R7.1.1, ADR
    # tipo-di-strategia-e-forza-relativa-deterministica).
    STRATEGY_KIND = "strategy_kind"
    CLASSIC_STRATEGY = "classic_strategy"
    STRATEGY_PARAMETERS = "strategy_parameters"
