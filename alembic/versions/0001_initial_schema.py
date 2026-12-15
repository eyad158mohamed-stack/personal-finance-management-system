"""Initial schema: the D3 tables, keys, constraints and indexes (D6 §4.7).

Drafted with autogenerate and reviewed by hand.

Revision ID: 0001
Revises: none
Create Date: 2026-12-14 20:43:26.830982
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "rate_limit_counters",
        sa.Column("scope", sa.Text(), nullable=False),
        sa.Column("key_version", sa.SmallInteger(), nullable=False),
        sa.Column("subject", sa.LargeBinary(), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("window_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "scope IN ('sign_in', 'reset_request', 'reset_complete', 'reset_complete_ip')",
            name=op.f("ck_rate_limit_counters_scope_values"),
        ),
        sa.CheckConstraint("count > 0", name=op.f("ck_rate_limit_counters_count_positive")),
        sa.CheckConstraint(
            "key_version > 0", name=op.f("ck_rate_limit_counters_key_version_positive")
        ),
        sa.CheckConstraint(
            "octet_length(subject) = 32", name=op.f("ck_rate_limit_counters_subject_length")
        ),
        sa.CheckConstraint(
            "window_end > window_start", name=op.f("ck_rate_limit_counters_window_order")
        ),
        sa.PrimaryKeyConstraint(
            "scope", "key_version", "subject", "window_start", name=op.f("pk_rate_limit_counters")
        ),
    )
    op.create_index(
        "ix_rate_limit_counters_window_end", "rate_limit_counters", ["window_end"], unique=False
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("full_name", sa.Text(), nullable=False),
        sa.Column("default_currency", sa.CHAR(length=3), nullable=False),
        sa.Column("time_zone", sa.Text(), server_default=sa.text("'UTC'"), nullable=False),
        sa.Column("role", sa.Text(), server_default=sa.text("'user'"), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'active'"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "default_currency ~ '^[A-Z]{3}$'", name=op.f("ck_users_default_currency_format")
        ),
        sa.CheckConstraint("role = 'user'", name=op.f("ck_users_role_user")),
        sa.CheckConstraint("status = 'active'", name=op.f("ck_users_status_active")),
        sa.CheckConstraint("char_length(email) <= 254", name=op.f("ck_users_email_length")),
        sa.CheckConstraint(
            "char_length(full_name) BETWEEN 1 AND 100", name=op.f("ck_users_full_name_length")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_table(
        "accounts",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("currency", sa.CHAR(length=3), nullable=False),
        sa.Column(
            "opening_balance",
            sa.Numeric(precision=14, scale=2),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("currency ~ '^[A-Z]{3}$'", name=op.f("ck_accounts_currency_format")),
        sa.CheckConstraint(
            "type IN ('checking', 'savings', 'cash', 'credit_card', 'other')",
            name=op.f("ck_accounts_type_values"),
        ),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 100", name=op.f("ck_accounts_name_length")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_accounts_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_accounts")),
        sa.UniqueConstraint(
            "id", "user_id", "currency", name=op.f("uq_accounts_id_user_id_currency")
        ),
        sa.UniqueConstraint("user_id", "name", name=op.f("uq_accounts_user_id_name")),
    )
    op.create_table(
        "categories",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("type IN ('income', 'expense')", name=op.f("ck_categories_type_values")),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 100", name=op.f("ck_categories_name_length")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_categories_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_categories")),
        sa.UniqueConstraint("id", "type", name=op.f("uq_categories_id_type")),
    )
    op.create_index(
        "uq_categories_system_name",
        "categories",
        [sa.literal_column("lower(name)"), "type"],
        unique=True,
        postgresql_where=sa.text("user_id IS NULL"),
    )
    op.create_index(
        "uq_categories_user_name",
        "categories",
        ["user_id", sa.literal_column("lower(name)"), "type"],
        unique=True,
        postgresql_where=sa.text("user_id IS NOT NULL"),
    )
    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "expires_at > created_at", name=op.f("ck_password_reset_tokens_expires_after_created")
        ),
        sa.CheckConstraint(
            "octet_length(token_hash) = 32", name=op.f("ck_password_reset_tokens_token_hash_length")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_password_reset_tokens_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_password_reset_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_password_reset_tokens_token_hash")),
        sa.UniqueConstraint("user_id", name=op.f("uq_password_reset_tokens_user_id")),
    )
    op.create_table(
        "token_families",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_token_families_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_token_families")),
    )
    op.create_index(op.f("ix_token_families_user_id"), "token_families", ["user_id"], unique=False)
    op.create_table(
        "budgets",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("category_type", sa.Text(), server_default=sa.text("'expense'"), nullable=False),
        sa.Column("currency", sa.CHAR(length=3), nullable=False),
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "category_type = 'expense'", name=op.f("ck_budgets_category_type_expense")
        ),
        sa.CheckConstraint("currency ~ '^[A-Z]{3}$'", name=op.f("ck_budgets_currency_format")),
        sa.CheckConstraint("amount > 0", name=op.f("ck_budgets_amount_positive")),
        sa.CheckConstraint("extract(day FROM month) = 1", name=op.f("ck_budgets_month_first_day")),
        sa.ForeignKeyConstraint(
            ["category_id", "category_type"],
            ["categories.id", "categories.type"],
            name=op.f("fk_budgets_category_id_category_type_categories"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_budgets_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_budgets")),
        sa.UniqueConstraint(
            "user_id",
            "category_id",
            "currency",
            "month",
            name=op.f("uq_budgets_user_id_category_id_currency_month"),
        ),
    )
    op.create_index("ix_budgets_category_id", "budgets", ["category_id"], unique=False)
    op.create_index("ix_budgets_user_id_month", "budgets", ["user_id", "month"], unique=False)
    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "expires_at > created_at", name=op.f("ck_refresh_tokens_expires_after_created")
        ),
        sa.CheckConstraint(
            "octet_length(token_hash) = 32", name=op.f("ck_refresh_tokens_token_hash_length")
        ),
        sa.ForeignKeyConstraint(
            ["family_id"],
            ["token_families.id"],
            name=op.f("fk_refresh_tokens_family_id_token_families"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_tokens_token_hash")),
    )
    op.create_index(
        op.f("ix_refresh_tokens_family_id"), "refresh_tokens", ["family_id"], unique=False
    )
    op.create_index(
        "uq_refresh_tokens_family_id_unused",
        "refresh_tokens",
        ["family_id"],
        unique=True,
        postgresql_where=sa.text("used_at IS NULL"),
    )
    op.create_table(
        "transfers",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("from_account_id", sa.Uuid(), nullable=False),
        sa.Column("to_account_id", sa.Uuid(), nullable=False),
        sa.Column("currency", sa.CHAR(length=3), nullable=False),
        sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("transfer_date", sa.Date(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("currency ~ '^[A-Z]{3}$'", name=op.f("ck_transfers_currency_format")),
        sa.CheckConstraint("amount > 0", name=op.f("ck_transfers_amount_positive")),
        sa.CheckConstraint(
            "char_length(description) <= 255", name=op.f("ck_transfers_description_length")
        ),
        sa.CheckConstraint(
            "to_account_id <> from_account_id", name=op.f("ck_transfers_accounts_differ")
        ),
        sa.ForeignKeyConstraint(
            ["from_account_id", "user_id", "currency"],
            ["accounts.id", "accounts.user_id", "accounts.currency"],
            name=op.f("fk_transfers_from_account_id_user_id_currency_accounts"),
        ),
        sa.ForeignKeyConstraint(
            ["to_account_id", "user_id", "currency"],
            ["accounts.id", "accounts.user_id", "accounts.currency"],
            name=op.f("fk_transfers_to_account_id_user_id_currency_accounts"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_transfers_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transfers")),
        sa.UniqueConstraint(
            "id", "user_id", "currency", name=op.f("uq_transfers_id_user_id_currency")
        ),
    )
    op.create_index("ix_transfers_from_account_id", "transfers", ["from_account_id"], unique=False)
    op.create_index("ix_transfers_to_account_id", "transfers", ["to_account_id"], unique=False)
    op.create_index(
        "ix_transfers_user_id_date",
        "transfers",
        ["user_id", sa.literal_column("transfer_date DESC"), "id"],
        unique=False,
    )
    op.create_table(
        "ledger_entries",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("currency", sa.CHAR(length=3), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=True),
        sa.Column("transfer_id", sa.Uuid(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(kind IN ('income', 'expense')) = (category_id IS NOT NULL)",
            name=op.f("ck_ledger_entries_category_iff_txn"),
        ),
        sa.CheckConstraint(
            "(kind IN ('transfer_out', 'transfer_in')) = (transfer_id IS NOT NULL)",
            name=op.f("ck_ledger_entries_transfer_iff_leg"),
        ),
        sa.CheckConstraint(
            "currency ~ '^[A-Z]{3}$'", name=op.f("ck_ledger_entries_currency_format")
        ),
        sa.CheckConstraint(
            "kind IN ('income', 'expense', 'transfer_out', 'transfer_in')",
            name=op.f("ck_ledger_entries_kind_values"),
        ),
        sa.CheckConstraint("amount > 0", name=op.f("ck_ledger_entries_amount_positive")),
        sa.CheckConstraint(
            "char_length(description) <= 255", name=op.f("ck_ledger_entries_description_length")
        ),
        sa.CheckConstraint(
            "char_length(notes) <= 2000", name=op.f("ck_ledger_entries_notes_length")
        ),
        sa.CheckConstraint(
            "transfer_id IS NULL OR (description IS NULL AND notes IS NULL)",
            name=op.f("ck_ledger_entries_leg_no_text"),
        ),
        sa.ForeignKeyConstraint(
            ["account_id", "user_id", "currency"],
            ["accounts.id", "accounts.user_id", "accounts.currency"],
            name=op.f("fk_ledger_entries_account_id_user_id_currency_accounts"),
        ),
        sa.ForeignKeyConstraint(
            ["category_id", "kind"],
            ["categories.id", "categories.type"],
            name=op.f("fk_ledger_entries_category_id_kind_categories"),
        ),
        sa.ForeignKeyConstraint(
            ["transfer_id", "user_id", "currency"],
            ["transfers.id", "transfers.user_id", "transfers.currency"],
            name=op.f("fk_ledger_entries_transfer_id_user_id_currency_transfers"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_ledger_entries_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ledger_entries")),
        sa.UniqueConstraint("transfer_id", "kind", name=op.f("uq_ledger_entries_transfer_id_kind")),
    )
    op.create_index(
        "ix_ledger_entries_account_id",
        "ledger_entries",
        ["account_id"],
        unique=False,
        postgresql_include=["kind", "amount"],
    )
    op.create_index(
        "ix_ledger_entries_budget_spent",
        "ledger_entries",
        ["user_id", "category_id", "entry_date"],
        unique=False,
        postgresql_include=["amount", "currency"],
        postgresql_where=sa.text("kind = 'expense'"),
    )
    op.create_index(
        "ix_ledger_entries_category_id", "ledger_entries", ["category_id"], unique=False
    )
    op.create_index(
        "ix_ledger_entries_reports",
        "ledger_entries",
        ["user_id", "currency", "entry_date"],
        unique=False,
        postgresql_include=["kind", "amount", "category_id"],
        postgresql_where=sa.text("transfer_id IS NULL"),
    )
    op.create_index(
        "ix_ledger_entries_txn_list",
        "ledger_entries",
        [
            "user_id",
            sa.literal_column("entry_date DESC"),
            sa.literal_column("created_at DESC"),
            "id",
        ],
        unique=False,
        postgresql_where=sa.text("transfer_id IS NULL"),
    )
    op.create_index("ix_ledger_entries_user_id", "ledger_entries", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_ledger_entries_user_id", table_name="ledger_entries")
    op.drop_index(
        "ix_ledger_entries_txn_list",
        table_name="ledger_entries",
        postgresql_where=sa.text("transfer_id IS NULL"),
    )
    op.drop_index(
        "ix_ledger_entries_reports",
        table_name="ledger_entries",
        postgresql_include=["kind", "amount", "category_id"],
        postgresql_where=sa.text("transfer_id IS NULL"),
    )
    op.drop_index("ix_ledger_entries_category_id", table_name="ledger_entries")
    op.drop_index(
        "ix_ledger_entries_budget_spent",
        table_name="ledger_entries",
        postgresql_include=["amount", "currency"],
        postgresql_where=sa.text("kind = 'expense'"),
    )
    op.drop_index(
        "ix_ledger_entries_account_id",
        table_name="ledger_entries",
        postgresql_include=["kind", "amount"],
    )
    op.drop_table("ledger_entries")
    op.drop_index("ix_transfers_user_id_date", table_name="transfers")
    op.drop_index("ix_transfers_to_account_id", table_name="transfers")
    op.drop_index("ix_transfers_from_account_id", table_name="transfers")
    op.drop_table("transfers")
    op.drop_index(
        "uq_refresh_tokens_family_id_unused",
        table_name="refresh_tokens",
        postgresql_where=sa.text("used_at IS NULL"),
    )
    op.drop_index(op.f("ix_refresh_tokens_family_id"), table_name="refresh_tokens")
    op.drop_table("refresh_tokens")
    op.drop_index("ix_budgets_user_id_month", table_name="budgets")
    op.drop_index("ix_budgets_category_id", table_name="budgets")
    op.drop_table("budgets")
    op.drop_index(op.f("ix_token_families_user_id"), table_name="token_families")
    op.drop_table("token_families")
    op.drop_table("password_reset_tokens")
    op.drop_index(
        "uq_categories_user_name",
        table_name="categories",
        postgresql_where=sa.text("user_id IS NOT NULL"),
    )
    op.drop_index(
        "uq_categories_system_name",
        table_name="categories",
        postgresql_where=sa.text("user_id IS NULL"),
    )
    op.drop_table("categories")
    op.drop_table("accounts")
    op.drop_table("users")
    op.drop_index("ix_rate_limit_counters_window_end", table_name="rate_limit_counters")
    op.drop_table("rate_limit_counters")
