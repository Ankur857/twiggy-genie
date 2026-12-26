"""Add Phase B/C/G schema upgrades: preview->order FK, order lifecycle timestamps, chat sessions/messages, indexes.

Revision ID: 0001_complete_schema
Revises:
Create Date: 2026-12-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001_complete_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_names(bind) -> set[str]:
    return set(sa.inspect(bind).get_table_names())


def _column_names(bind, table: str) -> set[str]:
    return {col["name"] for col in sa.inspect(bind).get_columns(table)}


def _index_names(bind, table: str) -> set[str]:
    return {idx["name"] for idx in sa.inspect(bind).get_indexes(table)}


def _fk_names(bind, table: str) -> set[str]:
    return {fk["name"] for fk in sa.inspect(bind).get_foreign_keys(table) if fk.get("name")}


def upgrade() -> None:
    bind = op.get_bind()
    tables = _table_names(bind)

    # Initialize a fresh database if no application tables exist.
    from database import Base
    import models

    if not tables.intersection(Base.metadata.tables):
        Base.metadata.create_all(bind=bind)
        return

    # 1. users.is_eval
    if "users" in tables:
        cols = _column_names(bind, "users")
        if "is_eval" not in cols:
            op.add_column(
                "users",
                sa.Column(
                    "is_eval",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.text("false"),
                ),
            )
        idxs = _index_names(bind, "users")
        if "ix_users_email" not in idxs:
            op.create_index("ix_users_email", "users", ["email"], unique=True)

    # 2. orders lifecycle timestamps, request_hash, constraints_json, notes, estimated_prep_minutes
    if "orders" in tables:
        cols = _column_names(bind, "orders")
        additions = [
            ("request_hash", sa.Column("request_hash", sa.String(64), nullable=True)),
            ("constraints_json", sa.Column("constraints_json", sa.JSON(), nullable=True)),
            ("estimated_prep_minutes", sa.Column("estimated_prep_minutes", sa.Integer(), nullable=True)),
            ("notes", sa.Column("notes", sa.Text(), nullable=True)),
            ("placed_at", sa.Column("placed_at", sa.DateTime(timezone=True), nullable=True)),
            ("preparing_at", sa.Column("preparing_at", sa.DateTime(timezone=True), nullable=True)),
            ("out_for_delivery_at", sa.Column("out_for_delivery_at", sa.DateTime(timezone=True), nullable=True)),
            ("delivered_at", sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True)),
        ]
        for col_name, col_def in additions:
            if col_name not in cols:
                op.add_column("orders", col_def)
        idxs = _index_names(bind, "orders")
        if "ix_orders_user_created" not in idxs:
            op.create_index("ix_orders_user_created", "orders", ["user_id", "created_at"])

    # 3. order_previews explicit order_id FK, restaurant_id, subtotal, delivery_fee, fingerprints
    if "order_previews" in tables:
        cols = _column_names(bind, "order_previews")
        additions = [
            ("order_id", sa.Column("order_id", sa.Integer(), nullable=True)),
            ("restaurant_id", sa.Column("restaurant_id", sa.String(10), nullable=True)),
            ("preferences_fingerprint", sa.Column("preferences_fingerprint", sa.String(64), nullable=True)),
            ("constraints_json", sa.Column("constraints_json", sa.JSON(), nullable=True)),
            ("subtotal", sa.Column("subtotal", sa.Integer(), nullable=True)),
            ("delivery_fee", sa.Column("delivery_fee", sa.Integer(), nullable=True)),
        ]
        for col_name, col_def in additions:
            if col_name not in cols:
                op.add_column("order_previews", col_def)

        fks = _fk_names(bind, "order_previews")
        if "fk_order_previews_order_id" not in fks:
            op.create_foreign_key(
                "fk_order_previews_order_id",
                "order_previews",
                "orders",
                ["order_id"],
                ["id"],
            )
        if "fk_order_previews_restaurant_id" not in fks:
            op.create_foreign_key(
                "fk_order_previews_restaurant_id",
                "order_previews",
                "restaurants",
                ["restaurant_id"],
                ["id"],
            )

        idxs = _index_names(bind, "order_previews")
        if "ix_order_previews_user_expires" not in idxs:
            op.create_index(
                "ix_order_previews_user_expires",
                "order_previews",
                ["user_id", "expires_at"],
            )
        if "uq_order_previews_order_id" not in idxs:
            op.create_unique_constraint(
                "uq_order_previews_order_id",
                "order_previews",
                ["order_id"],
            )

    # 4. Performance indexes on restaurants and dishes
    if "restaurants" in tables:
        idxs = _index_names(bind, "restaurants")
        for idx_name, col in [
            ("ix_restaurants_name", "name"),
            ("ix_restaurants_cuisine", "cuisine"),
            ("ix_restaurants_rating", "rating"),
            ("ix_restaurants_is_open", "is_open"),
        ]:
            if idx_name not in idxs:
                op.create_index(idx_name, "restaurants", [col])

    if "dishes" in tables:
        idxs = _index_names(bind, "dishes")
        for idx_name, col in [
            ("ix_dishes_name", "name"),
            ("ix_dishes_veg_type", "veg_type"),
            ("ix_dishes_jain_friendly", "jain_friendly"),
            ("ix_dishes_price", "price"),
        ]:
            if idx_name not in idxs:
                op.create_index(idx_name, "dishes", [col])

    # 5. chat_sessions & chat_messages tables
    if "chat_sessions" not in tables:
        op.create_table(
            "chat_sessions",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("title", sa.String(200), nullable=False, server_default="New Conversation"),
            sa.Column("state_json", sa.JSON(), nullable=False, server_default="{}"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_chat_sessions_user_id", "chat_sessions", ["user_id"])

    if "chat_messages" not in tables:
        op.create_table(
            "chat_messages",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column(
                "session_id",
                sa.String(36),
                sa.ForeignKey("chat_sessions.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("role", sa.String(20), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("tool_calls_json", sa.JSON(), nullable=True),
            sa.Column("structured_data_json", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_chat_messages_session_id", "chat_messages", ["session_id"])


def downgrade() -> None:
    bind = op.get_bind()
    tables = _table_names(bind)

    if "chat_messages" in tables:
        op.drop_table("chat_messages")
    if "chat_sessions" in tables:
        op.drop_table("chat_sessions")

    if "order_previews" in tables:
        cols = _column_names(bind, "order_previews")
        for col_name in [
            "delivery_fee",
            "subtotal",
            "constraints_json",
            "preferences_fingerprint",
            "restaurant_id",
            "order_id",
        ]:
            if col_name in cols:
                op.drop_column("order_previews", col_name)

    if "orders" in tables:
        cols = _column_names(bind, "orders")
        for col_name in [
            "delivered_at",
            "out_for_delivery_at",
            "preparing_at",
            "placed_at",
            "notes",
            "estimated_prep_minutes",
            "constraints_json",
            "request_hash",
        ]:
            if col_name in cols:
                op.drop_column("orders", col_name)

    if "users" in tables and "is_eval" in _column_names(bind, "users"):
        op.drop_column("users", "is_eval")
