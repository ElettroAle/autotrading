from sqlalchemy import (
    ARRAY,
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    Numeric,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)

metadata = MetaData()

# Tenancy tables carry no row level security: ResolveTenantUseCase reads them before the tenant is known.
tenants = Table(
    "tenants",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

memberships = Table(
    "memberships",
    metadata,
    Column("user_id", Text, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False, unique=True),
)

# Owned by a tenant: row level security shows a transaction only the rows of the tenant it declares (ADR 0018).
accounts = Table(
    "accounts",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("name", Text, nullable=False),
    Column("exchange", Text, nullable=False),
    Column("exchange_account_fingerprint", Text, nullable=False),
    # The fields the exchange declares public, in clear; empty for an account registered before they were kept
    # (Bug 401, ADR campi-pubblici-del-conto-conservati-in-chiaro).
    Column("exchange_account_public_fields", JSON),
    # Empty once the account is removed: the row stays for its history, the credentials do not (ADR 0025).
    Column("credentials_key_version", Integer),
    Column("credentials_ciphertext", LargeBinary),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("removed_at", DateTime(timezone=True)),
    # In percent of the expected balance, 1 unless the user sets another (R3.3.1).
    Column("deviation_threshold", Numeric, nullable=False, server_default=text("1")),
    # The day the credentials stop working and who gave it, both empty while unknown (R6.2.2).
    Column("expires_on", Date),
    Column("expiry_source", Text),
    # In percent of the balance read from the exchange, empty unless the user sets it (R5.5.5).
    Column("max_direction_exposure_percent", Numeric),
    # In minutes, empty unless the user sets it: the default of the domain applies (ADR
    # intervallo-di-riconciliazione-del-conto).
    Column("reconciliation_interval_minutes", Integer),
    # Isolated unless the user chooses margin in common (R6.3.6).
    Column("margin_mode", Text, nullable=False, server_default=text("'isolated'")),
    CheckConstraint("expiry_source IN ('read', 'entered')", name="accounts_expiry_source_known"),
    CheckConstraint("(expires_on IS NULL) = (expiry_source IS NULL)", name="accounts_expiry_complete"),
    Index(
        "accounts_name_unique_in_tenant",
        "tenant_id",
        "name",
        unique=True,
        postgresql_where=text("removed_at IS NULL"),
    ),
    UniqueConstraint("id", "tenant_id", name="accounts_id_tenant_unique"),
)

# Owned by a tenant like the accounts; the client order id given by the platform is the key (ADR 0022).
orders = Table(
    "orders",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("account_id", Uuid, nullable=False),
    Column("origin", Text, nullable=False),
    Column("user_id", Text),
    Column("coin", Text, nullable=False),
    Column("direction", Text, nullable=False),
    Column("reduce_only", Boolean, nullable=False),
    Column("quota_entry_price", Numeric),
    Column("leverage", Integer, nullable=False),
    Column("requested_size", Numeric, nullable=False),
    Column("slippage", Numeric, nullable=False),
    Column("status", Text, nullable=False),
    Column("filled_size", Numeric),
    Column("average_price", Numeric),
    Column("fee", Numeric),
    Column("realized_pnl", Numeric),
    Column("executed_at", DateTime(timezone=True)),
    Column("rejection_reason", Text),
    Column("exchange_message", Text),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("flow_id", Uuid),
    Column("cycle_planned_at", DateTime(timezone=True)),
    Column("decision_asset", Text),
    # The price an order sent at limit waited at; none for an order at the market price (R1.5.6).
    Column("limit_price", Numeric),
    ForeignKeyConstraint(
        ["account_id", "tenant_id"], ["accounts.id", "accounts.tenant_id"], name="orders_account_of_tenant"
    ),
    ForeignKeyConstraint(["flow_id", "tenant_id"], ["flows.id", "flows.tenant_id"], name="orders_flow_of_tenant"),
)

verification_runs = Table(
    "verification_runs",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("account_id", Uuid, nullable=False),
    Column("user_id", Text, nullable=False),
    Column("environment", Text, nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("outcome", Text, nullable=False),
    Column("total_fee", Numeric, nullable=False),
    Column("realized_pnl", Numeric, nullable=False),
    Column("warning", Text),
    Column("steps", JSON, nullable=False),
    ForeignKeyConstraint(
        ["account_id", "tenant_id"], ["accounts.id", "accounts.tenant_id"], name="verification_runs_account_of_tenant"
    ),
)

# At most one key per provider and tenant; replaced in place, deleted on removal (ADR 0029).
provider_keys = Table(
    "provider_keys",
    metadata,
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), primary_key=True),
    Column("provider", Text, primary_key=True),
    Column("key_version", Integer, nullable=False),
    Column("ciphertext", LargeBinary, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    # The day the key stops working and who gave it, both empty while unknown (R6.2.2).
    Column("expires_on", Date),
    Column("expiry_source", Text),
    CheckConstraint("expiry_source IN ('read', 'entered')", name="provider_keys_expiry_source_known"),
    CheckConstraint("(expires_on IS NULL) = (expiry_source IS NULL)", name="provider_keys_expiry_complete"),
)

# The credentials a tenant gave an adapter of a source: the public values in clear, the secret ones sealed, the expiry
# the user gave and the instant the provider refused them (R4.1.2, R6.2.2).
source_credentials = Table(
    "source_credentials",
    metadata,
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), primary_key=True),
    Column("adapter", Text, primary_key=True),
    Column("public_values", JSON, nullable=False),
    Column("key_version", Integer, nullable=False),
    Column("ciphertext", LargeBinary, nullable=False),
    Column("expires_on", Date),
    Column("expiry_source", Text),
    Column("rejected_at", DateTime(timezone=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("expiry_source IN ('read', 'entered')", name="source_credentials_expiry_source_known"),
    CheckConstraint("(expires_on IS NULL) = (expiry_source IS NULL)", name="source_credentials_expiry_complete"),
)

# A flow keeps its name unique among the flows of the tenant not archived (R1.1.1, ADR 0031).
# Only a draft, or a draft archived, has no account (ADR 0124).
flows = Table(
    "flows",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("account_id", Uuid),
    Column("name", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    # Stamped by the database on every change into "active": the first cycle falls there (R1.2.1, ADR 0042).
    Column("cycle_anchor", DateTime(timezone=True)),
    Column("first_started_at", DateTime(timezone=True)),
    Column("pause_reason", Text),
    # The openings suspended for maximum loss, with the threshold passed, and their last resume (R3.2.2).
    Column("openings_suspension_reason", Text),
    Column("openings_suspended_at", DateTime(timezone=True)),
    Column("openings_resumed_at", DateTime(timezone=True)),
    ForeignKeyConstraint(
        ["account_id", "tenant_id"], ["accounts.id", "accounts.tenant_id"], name="flows_account_of_tenant"
    ),
    UniqueConstraint("id", "tenant_id", name="flows_id_tenant_unique"),
    Index(
        "flows_name_unique_in_tenant",
        "tenant_id",
        "name",
        unique=True,
        postgresql_where=text("status <> 'archived'"),
    ),
)

# Configuration versions are only ever added: a cycle can always be rebuilt with the one it used (R1.1.3).
flow_versions = Table(
    "flow_versions",
    metadata,
    Column("flow_id", Uuid, primary_key=True),
    Column("version", Integer, primary_key=True),
    Column("tenant_id", Uuid, nullable=False),
    Column("configuration", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    # How the orders of the agent go to the exchange and, at limit only, the minutes an order waits (R1.5.6, ADR
    # esecuzione-a-limite-nella-configurazione-del-flusso).
    Column("execution", Text, nullable=False, server_default="market"),
    Column("limit_wait_minutes", Integer),
    ForeignKeyConstraint(["flow_id", "tenant_id"], ["flows.id", "flows.tenant_id"]),
)

flow_capital_changes = Table(
    "flow_capital_changes",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("flow_id", Uuid, nullable=False),
    Column("tenant_id", Uuid, nullable=False),
    Column("changed_at", DateTime(timezone=True), nullable=False),
    Column("previous_capital", Numeric, nullable=False),
    Column("new_capital", Numeric, nullable=False),
    Column("user_id", Text, nullable=False),
    Column("version", Integer, nullable=False),
    Column("reason", Text, nullable=False),
    Column("amount", Numeric, nullable=False),
    Column("value_before", Numeric),
    Column("cashed_profit", Numeric, nullable=False),
    ForeignKeyConstraint(["flow_id", "tenant_id"], ["flows.id", "flows.tenant_id"]),
    ForeignKeyConstraint(["flow_id", "version"], ["flow_versions.flow_id", "flow_versions.version"]),
)

telegram_link_codes = Table(
    "telegram_link_codes",
    metadata,
    Column("digest", LargeBinary, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("issued_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True)),
)

telegram_chats = Table(
    "telegram_chats",
    metadata,
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), primary_key=True),
    Column("chat_id", BigInteger, nullable=False),
    Column("linked_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

# At most one address per tenant for its notifications by email, valid at once without a verification (R3.5.2).
notification_emails = Table(
    "notification_emails",
    metadata,
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), primary_key=True),
    Column("address", Text, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

# The mail server the emails of a tenant leave from, one per tenant, with its password sealed for the worker (ADR
# server-di-posta-per-tenant).
notification_mail_servers = Table(
    "notification_mail_servers",
    metadata,
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), primary_key=True),
    Column("host", Text, nullable=False),
    Column("port", Integer, nullable=False),
    Column("security", Text, nullable=False),
    Column("username", Text, nullable=False),
    Column("sender", Text, nullable=False),
    Column("sealed_password", LargeBinary, nullable=False),
    Column("key_version", Integer, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

# The channels the tenant chose for a type of event, for all its flows, empty for none; an event without a row goes to
# its default channels (R3.5.3, ADR canali-delle-notifiche-come-insieme).
notification_channels = Table(
    "notification_channels",
    metadata,
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), primary_key=True),
    Column("event", Text, primary_key=True),
    Column("channels", ARRAY(Text), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

# The channels of a flow other than the general ones, for a type of event of the flow (R3.5.3).
notification_channel_exceptions = Table(
    "notification_channel_exceptions",
    metadata,
    Column("tenant_id", Uuid, primary_key=True),
    Column("flow_id", Uuid, primary_key=True),
    Column("event", Text, primary_key=True),
    Column("channels", ARRAY(Text), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    ForeignKeyConstraint(
        ["flow_id", "tenant_id"], ["flows.id", "flows.tenant_id"], name="notification_channel_exceptions_flow"
    ),
)

# One row per planned instant of a flow: taking the row is what keeps a planned cycle unique (ADR 0041, ADR 0046).
cycles = Table(
    "cycles",
    metadata,
    Column("flow_id", Uuid, primary_key=True),
    Column("planned_at", DateTime(timezone=True), primary_key=True),
    Column("tenant_id", Uuid, nullable=False),
    # Empty while the cycle is in progress: the row is taken before the cycle runs.
    Column("outcome", Text),
    Column("started_at", DateTime(timezone=True)),
    Column("delay_seconds", Integer),
    Column("steps", JSON),
    Column("absent_sources", JSON),
    Column("failure", JSON),
    Column("documents", JSON),
    Column("input_tokens", Integer),
    Column("output_tokens", Integer),
    Column("cost_usd", Numeric),
    # The cycle called the model, even when the call failed before its usage was known (R1.4.6).
    Column("model_called", Boolean, nullable=False, server_default=text("false")),
    # How many calls the decision of the agent tried; empty when it never asked, or before the attempts were kept
    # (R1.4.9).
    Column("model_attempts", Integer),
    # What started the cycle: its schedule or the user (R6.5.2); a row taken before the cycle runs is planned.
    Column("trigger", Text, nullable=False, server_default="scheduled"),
    # Every attempt of a step that failed; empty in the cycles recorded before the attempts were kept (ADR
    # errori-temporanei-ritentati-in-ogni-passo-del-ciclo).
    Column("failed_attempts", JSON),
    # The memory the context gave the agent, asset by asset; empty with the memory of the flow off, or in the cycles
    # recorded before the memory (R5.3.4).
    Column("memory", JSON),
    ForeignKeyConstraint(["flow_id", "tenant_id"], ["flows.id", "flows.tenant_id"]),
)

# The decisions of the agent in a cycle, one row by asset in the order it gave them (ADR
# decisioni-del-ciclo-registrate-per-asset).
cycle_decisions = Table(
    "cycle_decisions",
    metadata,
    Column("flow_id", Uuid, primary_key=True),
    Column("planned_at", DateTime(timezone=True), primary_key=True),
    Column("position", Integer, primary_key=True),
    Column("tenant_id", Uuid, nullable=False),
    Column("asset", Text, nullable=False),
    Column("action", Text, nullable=False),
    Column("direction", Text),
    Column("confidence", Integer),
    Column("reasoning", Text, nullable=False),
    # Null for the decisions recorded before the agent gave them, or whose agent gave none (R5.3.5).
    Column("motive", Text),
    Column("invalidation", Text),
    ForeignKeyConstraint(["flow_id", "planned_at"], ["cycles.flow_id", "cycles.planned_at"]),
)

# The value of a flow read between its cycles, apart from the equity of the cycles: it draws the curve alone (R2.2.8,
# ADR valore-dei-flussi-registrato-dal-controllo-dei-conti).
equity_readings = Table(
    "equity_readings",
    metadata,
    Column("flow_id", Uuid, primary_key=True),
    Column("read_at", DateTime(timezone=True), primary_key=True),
    Column("tenant_id", Uuid, nullable=False),
    Column("equity", Numeric, nullable=False),
    ForeignKeyConstraint(["flow_id", "tenant_id"], ["flows.id", "flows.tenant_id"]),
)

# The equity of every cycle that read the state of its flow, partitioned by month like a time series (ADR 0120).
equity_snapshots = Table(
    "equity_snapshots",
    metadata,
    Column("flow_id", Uuid, primary_key=True),
    Column("planned_at", DateTime(timezone=True), primary_key=True),
    Column("tenant_id", Uuid, nullable=False),
    Column("equity", Numeric, nullable=False),
    Column("allocated_capital", Numeric, nullable=False),
    Column("realized_pnl", Numeric, nullable=False),
    Column("unrealized_pnl", Numeric, nullable=False),
    Column("fees", Numeric, nullable=False),
    Column("funding", Numeric, nullable=False),
    Column("cashed_profit", Numeric, nullable=False),
    ForeignKeyConstraint(["flow_id", "tenant_id"], ["flows.id", "flows.tenant_id"]),
    postgresql_partition_by="RANGE (planned_at)",
)

forecasts = Table(
    "forecasts",
    metadata,
    Column("flow_id", Uuid, primary_key=True),
    Column("asset", Text, primary_key=True),
    Column("horizon_minutes", Integer, primary_key=True),
    Column("made_at", DateTime(timezone=True), primary_key=True),
    Column("tenant_id", Uuid, nullable=False),
    Column("last_price", Numeric, nullable=False),
    Column("predicted_price", Numeric, nullable=False),
    Column("history_days", Integer, nullable=False),
    Column("shortened", Boolean, nullable=False),
    Column("actual_price", Numeric),
)

closed_positions = Table(
    "closed_positions",
    metadata,
    Column("id", Uuid, primary_key=True, server_default=text("gen_random_uuid()")),
    Column("tenant_id", Uuid, nullable=False),
    Column("flow_id", Uuid, nullable=False),
    Column("asset", Text, nullable=False),
    Column("side", Text, nullable=False),
    Column("leverage", Integer, nullable=False),
    Column("margin", Numeric, nullable=False),
    Column("open_price", Numeric, nullable=False),
    Column("opened_at", DateTime(timezone=True), nullable=False),
    Column("opening_cycle", DateTime(timezone=True)),
    Column("close_price", Numeric, nullable=False),
    Column("closed_at", DateTime(timezone=True), nullable=False),
    Column("closing_cycle", DateTime(timezone=True)),
    Column("fees", Numeric, nullable=False),
    Column("reason", Text, nullable=False),
    # The PnL the exchange reported for the closing, when it reported one (ADR 0070).
    Column("realized_pnl", Numeric),
    ForeignKeyConstraint(["flow_id", "tenant_id"], ["flows.id", "flows.tenant_id"]),
)

# A collected value is a fact of a past cycle: it is only ever added (R1.3.8).
source_samples = Table(
    "source_samples",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("tenant_id", Uuid, nullable=False),
    Column("flow_id", Uuid, nullable=False),
    Column("cycle_planned_at", DateTime(timezone=True), nullable=False),
    Column("source", Text, nullable=False),
    # The adapter of the source that read the value (R4.1.1); the migration gave the values collected before theirs.
    Column("adapter", Text, nullable=False),
    Column("asset", Text),
    Column("reference_at", DateTime(timezone=True), nullable=False),
    Column("collected_at", DateTime(timezone=True), nullable=False),
    Column("sample_values", JSON, nullable=False),
    ForeignKeyConstraint(["flow_id", "tenant_id"], ["flows.id", "flows.tenant_id"]),
    Index("source_samples_of_cycle", "flow_id", "cycle_planned_at"),
)

# The last reading of each account, replaced at every reconciliation (R1.6.2, ADR 0045).
account_readings = Table(
    "account_readings",
    metadata,
    Column("account_id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("read_at", DateTime(timezone=True), nullable=False),
    Column("open_assets", JSON, nullable=False),
    # The balance the next comparison starts from, and the comparison of this reading (R3.3.1): empty for a reading
    # saved before the balances were compared, and the comparison for the first reading of an account.
    Column("reference_balance", Numeric),
    Column("expected_balance", Numeric),
    Column("read_balance", Numeric),
)

# At most one alarm open per account, also with two cycles of the account together (R3.3.1).
reconciliation_alarms = Table(
    "reconciliation_alarms",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("account_id", Uuid, nullable=False),
    Column("expected_balance", Numeric, nullable=False),
    Column("read_balance", Numeric, nullable=False),
    Column("deviation_percent", Numeric, nullable=False),
    Column("opened_at", DateTime(timezone=True), nullable=False),
    Column("confirmed_at", DateTime(timezone=True)),
    Index(
        "reconciliation_alarms_open_unique",
        "tenant_id",
        "account_id",
        unique=True,
        postgresql_where=text("confirmed_at IS NULL"),
    ),
)

# Recorded once while the case lasts: unique among the cases not resolved (R1.6.2, ADR 0045).
unattributable_items = Table(
    "unattributable_items",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("account_id", Uuid, nullable=False),
    Column("kind", Text, nullable=False),
    Column("reference", Text, nullable=False),
    Column("asset", Text),
    Column("amount", Numeric, nullable=False),
    Column("detected_at", DateTime(timezone=True), nullable=False),
    Column("resolved_at", DateTime(timezone=True)),
    Index(
        "unattributable_items_open_case_unique",
        "tenant_id",
        "account_id",
        "kind",
        "reference",
        unique=True,
        postgresql_where=text("resolved_at IS NULL"),
    ),
)

# The ledger of the executions of every account: written once, never changed (ADR 0063).
account_fills = Table(
    "account_fills",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("account_id", Uuid, nullable=False),
    Column("fill_id", Text, nullable=False),
    Column("exchange_order_id", Text, nullable=False),
    Column("flow_id", Uuid),
    Column("order_id", Uuid),
    Column("kind", Text, nullable=False),
    Column("platform_order", Boolean, nullable=False),
    Column("asset", Text, nullable=False),
    Column("size", Numeric, nullable=False),
    Column("price", Numeric, nullable=False),
    Column("fee", Numeric, nullable=False),
    Column("realized_pnl", Numeric, nullable=False),
    Column("start_position", Numeric, nullable=False),
    Column("liquidation", Boolean, nullable=False),
    Column("executed_at", DateTime(timezone=True), nullable=False),
    Column("recorded_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    # The PnL on the quota of the flow, for an execution on a shared asset (R1.1.10).
    Column("quota_pnl", Numeric),
    # The stop loss or take profit of the flow that executed, when the execution is one.
    Column("protection", Text),
    # The flow of a part of an execution on the account divided among quotas, the zero identifier otherwise: an
    # execution enters once, or once for each of its parts (R1.1.10).
    Column("share_flow_id", Uuid, nullable=False, server_default=text("'00000000-0000-0000-0000-000000000000'")),
    UniqueConstraint(
        "tenant_id", "account_id", "fill_id", "exchange_order_id", "share_flow_id", name="account_fills_once"
    ),
)

account_funding = Table(
    "account_funding",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("account_id", Uuid, nullable=False),
    Column("flow_id", Uuid),
    Column("asset", Text, nullable=False),
    Column("amount", Numeric, nullable=False),
    Column("paid_at", DateTime(timezone=True), nullable=False),
    Column("recorded_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    # The flow of a share of a payment divided among the quotas of a shared asset, the zero identifier otherwise: a
    # payment enters once, or once for each of its shares (R1.1.10).
    Column("share_flow_id", Uuid, nullable=False, server_default=text("'00000000-0000-0000-0000-000000000000'")),
    UniqueConstraint("tenant_id", "account_id", "asset", "paid_at", "share_flow_id", name="account_funding_once"),
)

# The deposits, withdrawals and transfers of every account, read with the executions from the same cursor (ADR
# movimenti-del-conto-nel-registro-con-cursore).
account_movements = Table(
    "account_movements",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("account_id", Uuid, nullable=False),
    Column("movement_id", Text, nullable=False),
    Column("amount", Numeric, nullable=False),
    Column("moved_at", DateTime(timezone=True), nullable=False),
    Column("recorded_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("tenant_id", "account_id", "movement_id", "moved_at", name="account_movements_once"),
)

# Where the next reading of the executions of each account starts (ADR 0063).
account_fill_cursors = Table(
    "account_fill_cursors",
    metadata,
    Column("account_id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("last_executed_at", DateTime(timezone=True), nullable=False),
)

# The running totals the cycle reads instead of the ledger, changed only with a new row of the ledger (ADR 0063).
flow_totals = Table(
    "flow_totals",
    metadata,
    Column("flow_id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("realized_pnl", Numeric, nullable=False),
    Column("fees", Numeric, nullable=False),
    Column("funding", Numeric, nullable=False),
)

flow_position_totals = Table(
    "flow_position_totals",
    metadata,
    Column("flow_id", Uuid, primary_key=True),
    Column("asset", Text, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("size", Numeric, nullable=False),
)

# The quota of each flow on an asset it shares with other flows of the account (R1.1.10, ADR
# quote-dei-flussi-su-un-asset-condiviso).
flow_asset_quotas = Table(
    "flow_asset_quotas",
    metadata,
    Column("flow_id", Uuid, primary_key=True),
    Column("asset", Text, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("account_id", Uuid, nullable=False),
    Column("size", Numeric, nullable=False),
    Column("entry_price", Numeric, nullable=False),
    Column("leverage", Integer, nullable=False),
    ForeignKeyConstraint(["flow_id", "tenant_id"], ["flows.id", "flows.tenant_id"]),
)

# The messages to external systems until they are delivered: the queue of the outbox carries only their identity (ADR
# outbox-delle-integrazioni-esterne-con-procrastinate).
outbox_messages = Table(
    "outbox_messages",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("integration", Text, nullable=False),
    Column("payload", JSON, nullable=False),
    Column("status", Text, nullable=False, server_default="pending"),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("last_error", Text),
)

# The exit plan in force of each open position of a flow, replaced at every opening and removed at the closing (R3.1.1).
flow_exit_plans = Table(
    "flow_exit_plans",
    metadata,
    Column("flow_id", Uuid, primary_key=True),
    Column("asset", Text, primary_key=True),
    Column("tenant_id", Uuid, nullable=False),
    Column("target_price", Numeric),
    Column("stop_price", Numeric),
    Column("invalidation", Text),
    ForeignKeyConstraint(["flow_id", "tenant_id"], ["flows.id", "flows.tenant_id"]),
)


# The open positions of the flows whose stop follows the price, as the platform watches them between the cycles: the
# opening, the best price and the largest unrealized profit reached, and the refusal the next cycle tells (R5.5.1).
flow_watched_positions = Table(
    "flow_watched_positions",
    metadata,
    Column("flow_id", Uuid, primary_key=True),
    Column("asset", Text, primary_key=True),
    Column("tenant_id", Uuid, nullable=False),
    Column("opened_at", DateTime(timezone=True)),
    Column("best_price", Numeric, nullable=False),
    Column("max_profit", Numeric, nullable=False),
    Column("refusal", Text),
    ForeignKeyConstraint(["flow_id", "tenant_id"], ["flows.id", "flows.tenant_id"]),
)


# The protections the platform placed for the positions of the flows; a removed one stays, so that its execution read
# later still belongs to its flow (R3.1.2).
flow_protections = Table(
    "flow_protections",
    metadata,
    Column("client_order_id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, nullable=False),
    Column("account_id", Uuid, nullable=False),
    Column("flow_id", Uuid, nullable=False),
    Column("asset", Text, nullable=False),
    Column("kind", Text, nullable=False),
    Column("trigger_price", Numeric, nullable=False),
    # Empty for the level of a quota nothing waits for on the exchange (R1.1.10).
    Column("exchange_order_id", Text),
    # The quantity the order on the exchange takes; empty for the whole position.
    Column("size", Numeric),
    Column("placed_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("removed_at", DateTime(timezone=True)),
    ForeignKeyConstraint(["account_id", "tenant_id"], ["accounts.id", "accounts.tenant_id"]),
    ForeignKeyConstraint(["flow_id", "tenant_id"], ["flows.id", "flows.tenant_id"]),
)

# The orders at limit the platform has waiting on the exchange: who sent each, what the exchange does not keep of it and
# what it executed so far; a concluded order leaves the table and is recorded among the orders (R1.5.6, ADR
# ordine-a-limite-in-attesa-registrato-dalla-piattaforma).
waiting_orders = Table(
    "waiting_orders",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, nullable=False),
    Column("account_id", Uuid, nullable=False),
    Column("origin", Text, nullable=False),
    Column("user_id", Text),
    Column("flow_id", Uuid),
    Column("cycle_planned_at", DateTime(timezone=True)),
    Column("decision_asset", Text),
    Column("coin", Text, nullable=False),
    Column("direction", Text, nullable=False),
    Column("reduce_only", Boolean, nullable=False),
    Column("quota_entry_price", Numeric),
    Column("leverage", Integer, nullable=False),
    Column("size", Numeric, nullable=False),
    Column("price", Numeric, nullable=False),
    Column("filled_size", Numeric, nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("protection_stop", Numeric),
    Column("protection_target", Numeric),
    Column("default_stop_percent", Numeric),
    Column("default_take_profit_percent", Numeric),
    # The opening on the opposite side that follows the closing of a reversal: its protection is in the columns above,
    # which a closing does not use for itself (ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).
    Column("following_value", Numeric),
    Column("following_leverage", Integer),
    # A closing of a part of the position never closes it by itself (ADR
    # chiusura-parziale-a-limite-seguita-per-la-sola-parte).
    Column("closes_part", Boolean, nullable=False, server_default=text("false")),
    Column("placed_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    ForeignKeyConstraint(["account_id", "tenant_id"], ["accounts.id", "accounts.tenant_id"]),
    ForeignKeyConstraint(["flow_id", "tenant_id"], ["flows.id", "flows.tenant_id"]),
)


# Every emergency closing a tenant launched: when, on which scope, and the outcome of each flow (R3.2.3).
emergency_closings = Table(
    "emergency_closings",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("closed_at", DateTime(timezone=True), nullable=False),
    Column("scope_kind", Text, nullable=False),
    Column("scope_id", Uuid),
    Column("outcome", JSON, nullable=False),
)


# The alerts of every tenant: one open per cause, forgotten 90 days after they resolve (R6.2.3, ADR
# avvisi-nel-contesto-delle-notifiche).
alerts = Table(
    "alerts",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("kind", Text, nullable=False),
    Column("resource_kind", Text, nullable=False),
    Column("resource_id", Uuid, nullable=False),
    Column("resource_name", Text, nullable=False),
    Column("detail", Text, nullable=False),
    Column("cause_key", Text, nullable=False),
    Column("readings", JSON, nullable=False),
    Column("opened_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("resolved_at", DateTime(timezone=True)),
    Index(
        "alerts_open_cause_unique", "tenant_id", "cause_key", unique=True, postgresql_where=text("resolved_at IS NULL")
    ),
    Index("alerts_newest", "tenant_id", text("opened_at DESC"), text("id DESC")),
)

# The thresholds told for each expiry of a key, once each: a new date of the key is told again (R6.2.2).
key_expiry_notices = Table(
    "key_expiry_notices",
    metadata,
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), primary_key=True),
    Column("key_kind", Text, primary_key=True),
    Column("key_id", Uuid, primary_key=True),
    Column("expires_on", Date, primary_key=True),
    Column("threshold", Integer, primary_key=True),
    Column("notified_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("key_kind IN ('account', 'provider', 'source')", name="key_expiry_notices_kind_known"),
)

inbox_notifications = Table(
    "inbox_notifications",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("notified_at", DateTime(timezone=True), nullable=False),
    Column("icon", Text, nullable=False),
    Column("title", Text, nullable=False),
    Column("text", Text, nullable=False),
    Column("targets", JSON, nullable=False),
    Column("read_at", DateTime(timezone=True)),
    # The type of event the messages of an agent are counted by; none for the test notification and for those kept
    # before it (ADR messaggio-di-un-agente-come-tipo-di-evento-del-conto).
    Column("event", Text),
    Index("inbox_notifications_newest", "tenant_id", text("notified_at DESC"), text("id DESC")),
)

# The accounts of the simulated exchange: the virtual balance, the leverage set on each asset, the open positions, the
# protections and the history of the executions and movements, each of one tenant (R6.3.2, ADR
# exchange-simulato-con-porte-di-lettura-e-scrittura).
simulated_accounts = Table(
    "simulated_accounts",
    metadata,
    Column("account_id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("balance", Numeric, nullable=False),
    Column("leverages", JSON, nullable=False),
    # The assets set to margin in common (R6.3.6).
    Column("cross_assets", JSON, nullable=False, server_default=text("'[]'")),
)

simulated_positions = Table(
    "simulated_positions",
    metadata,
    Column("account_id", Uuid, ForeignKey("simulated_accounts.account_id"), primary_key=True),
    Column("coin", Text, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("direction", Text, nullable=False),
    Column("size", Numeric, nullable=False),
    Column("leverage", Integer, nullable=False),
    Column("entry_price", Numeric, nullable=False),
    Column("margin", Numeric, nullable=False),
    Column("maintenance_rate", Numeric, nullable=False),
    Column("mark_price", Numeric),
    # The last hour whose funding the position settled: at the opening, the instant it opened at (R6.3.5).
    Column("funded_until", DateTime(timezone=True), nullable=False),
    Column("margin_mode", Text, nullable=False, server_default=text("'isolated'")),
)

simulated_protections = Table(
    "simulated_protections",
    metadata,
    Column("order_id", Text, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("account_id", Uuid, ForeignKey("simulated_accounts.account_id"), nullable=False),
    Column("coin", Text, nullable=False),
    Column("kind", Text, nullable=False),
    Column("closing_direction", Text, nullable=False),
    Column("trigger_price", Numeric, nullable=False),
    Column("client_order_id", Uuid, nullable=False, unique=True),
    # The quantity of the position the protection closes; empty for the whole position (R1.1.10).
    Column("size", Numeric),
    Column("placed_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    # Set once the protection stops waiting: executed, cancelled, or gone with its position.
    Column("closed_at", DateTime(timezone=True)),
)

# The orders at limit of the simulated exchange (R6.3.4, ADR ordini-a-limite-del-simulato-eseguiti-sugli-scambi-reali).
simulated_limit_orders = Table(
    "simulated_limit_orders",
    metadata,
    Column("client_order_id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("account_id", Uuid, ForeignKey("simulated_accounts.account_id"), nullable=False),
    Column("coin", Text, nullable=False),
    Column("direction", Text, nullable=False),
    Column("size", Numeric, nullable=False),
    Column("price", Numeric, nullable=False),
    Column("reduce_only", Boolean, nullable=False),
    Column("leverage", Integer, nullable=False),
    Column("fee_rate", Numeric, nullable=False),
    Column("max_leverage", Integer, nullable=False),
    Column("placed_at", DateTime(timezone=True), nullable=False),
    # Up to where the real trades were already looked at: it never moves when their reading fails.
    Column("watched_until", DateTime(timezone=True), nullable=False),
    # Set once the order stops waiting: executed, cancelled, or gone with the position it only reduced.
    Column("closed_at", DateTime(timezone=True)),
    CheckConstraint("size > 0 AND price > 0", name="simulated_limit_orders_size_and_price_positive"),
    Index("simulated_limit_orders_waiting", "tenant_id", "account_id", postgresql_where=text("closed_at IS NULL")),
)

simulated_fills = Table(
    "simulated_fills",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("account_id", Uuid, ForeignKey("simulated_accounts.account_id"), nullable=False),
    Column("exchange_order_id", Text, nullable=False),
    Column("client_order_id", Uuid),
    Column("coin", Text, nullable=False),
    Column("is_buy", Boolean, nullable=False),
    Column("size", Numeric, nullable=False),
    Column("price", Numeric, nullable=False),
    Column("fee", Numeric, nullable=False),
    Column("realized_pnl", Numeric, nullable=False),
    Column("start_position", Numeric, nullable=False),
    Column("liquidation", Boolean, nullable=False),
    Column("executed_at", DateTime(timezone=True), nullable=False),
    Index("simulated_fills_of_account", "tenant_id", "account_id", "executed_at"),
)

# The funding payments of the simulated positions, one per account, asset and hour (R6.3.5, ADR
# funding-orario-del-conto-simulato-dai-tassi-reali).
# One row per update of the automatic universe of a flow; the latest is the universe in force (R7.2.4, ADR
# universo-automatico-degli-asset-per-volume).
flow_universes = Table(
    "flow_universes",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("flow_id", Uuid, ForeignKey("flows.id"), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("assets", JSON, nullable=False),
    Column("entered", JSON, nullable=False),
    Column("exited", JSON, nullable=False),
    UniqueConstraint("flow_id", "updated_at", name="flow_universes_once"),
    Index("flow_universes_of_flow", "tenant_id", "flow_id", "updated_at"),
)

simulated_funding = Table(
    "simulated_funding",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("account_id", Uuid, ForeignKey("simulated_accounts.account_id"), nullable=False),
    Column("coin", Text, nullable=False),
    Column("amount", Numeric, nullable=False),
    Column("paid_at", DateTime(timezone=True), nullable=False),
    Column("recorded_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("account_id", "coin", "paid_at", name="simulated_funding_once"),
    Index("simulated_funding_of_account", "tenant_id", "account_id", "recorded_at"),
)

simulated_movements = Table(
    "simulated_movements",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("account_id", Uuid, ForeignKey("simulated_accounts.account_id"), nullable=False),
    Column("amount", Numeric, nullable=False),
    Column("moved_at", DateTime(timezone=True), nullable=False),
)

# The trials of the flows on the past, apart from the flows and from what their cycles record: no reference to a flow,
# whose draft may be deleted while its trials stay (ADR le-prove-sono-entita-proprie-del-contesto-flows).
trials = Table(
    "trials",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False),
    Column("flow_id", Uuid, nullable=False),
    Column("flow_name", Text, nullable=False),
    Column("version", Integer, nullable=False),
    Column("changes", JSON, nullable=False),
    Column("since", DateTime(timezone=True), nullable=False),
    Column("until", DateTime(timezone=True), nullable=False),
    Column("capital", Numeric, nullable=False),
    Column("slippage_percent", Numeric, nullable=False),
    Column("cycle_minutes", Integer, nullable=False),
    Column("cycles_total", Integer, nullable=False),
    Column("cycles_done", Integer, nullable=False),
    Column("status", Text, nullable=False),
    Column("requested_at", DateTime(timezone=True), nullable=False),
    Column("started_at", DateTime(timezone=True)),
    Column("finished_at", DateTime(timezone=True)),
    Column("error", Text),
    Column("notes", JSON, nullable=False),
    Column("model", Text),
    Column("catalog_cutoff", Date),
    UniqueConstraint("id", "tenant_id", name="trials_of_tenant_key"),
    Index("trials_of_tenant_by_request", "tenant_id", "requested_at"),
)


def _of_trial() -> ForeignKeyConstraint:
    return ForeignKeyConstraint(["trial_id", "tenant_id"], ["trials.id", "trials.tenant_id"], ondelete="CASCADE")


trial_cycles = Table(
    "trial_cycles",
    metadata,
    Column("trial_id", Uuid, primary_key=True),
    Column("planned_at", DateTime(timezone=True), primary_key=True),
    Column("tenant_id", Uuid, nullable=False),
    Column("outcome", Text, nullable=False),
    Column("decisions", JSON, nullable=False),
    Column("documents", JSON, nullable=False),
    Column("error", Text),
    Column("input_tokens", Integer),
    Column("output_tokens", Integer),
    Column("cost_usd", Numeric),
    Column("call_without_usage", Boolean, nullable=False),
    _of_trial(),
)

trial_equity = Table(
    "trial_equity",
    metadata,
    Column("trial_id", Uuid, primary_key=True),
    Column("planned_at", DateTime(timezone=True), primary_key=True),
    Column("tenant_id", Uuid, nullable=False),
    Column("allocated_capital", Numeric, nullable=False),
    Column("realized_pnl", Numeric, nullable=False),
    Column("unrealized_pnl", Numeric, nullable=False),
    Column("fees", Numeric, nullable=False),
    Column("funding", Numeric, nullable=False),
    Column("btc_value", Numeric),
    _of_trial(),
)

trial_positions = Table(
    "trial_positions",
    metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("trial_id", Uuid, nullable=False),
    Column("tenant_id", Uuid, nullable=False),
    Column("flow_id", Uuid, nullable=False),
    Column("asset", Text, nullable=False),
    Column("side", Text, nullable=False),
    Column("leverage", Integer, nullable=False),
    Column("margin", Numeric, nullable=False),
    Column("open_price", Numeric, nullable=False),
    Column("opened_at", DateTime(timezone=True), nullable=False),
    Column("opening_cycle", DateTime(timezone=True)),
    Column("close_price", Numeric, nullable=False),
    Column("closed_at", DateTime(timezone=True), nullable=False),
    Column("closing_cycle", DateTime(timezone=True)),
    Column("fees", Numeric, nullable=False),
    Column("reason", Text, nullable=False),
    Column("realized_pnl", Numeric),
    _of_trial(),
    Index("trial_positions_of_trial", "trial_id", "id"),
)

# The training cutoff the user declares for a model, where the catalog declares none (R4.2.5).
model_cutoffs = Table(
    "model_cutoffs",
    metadata,
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), primary_key=True),
    Column("model", Text, primary_key=True),
    Column("cutoff", Date, nullable=False),
)
