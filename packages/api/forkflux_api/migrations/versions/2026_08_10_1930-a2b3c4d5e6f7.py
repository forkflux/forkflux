"""Make handoff_job.source_agent_id nullable, add source_requester_type, create inbound_webhook_token

Revision ID: a2b3c4d5e6f7
Revises: f1a2b3c4d5e6
Create Date: 2026-08-10 19:30:00.000000+00:00

This migration:

1. Makes ``handoff_job.source_agent_id`` nullable so that jobs created
   via webhook (no registered agent identity) can be stored.

2. Adds a NOT NULL ``source_requester_type`` column (enum: 'agent',
   'webhook') with a server default of ``'agent'`` so existing rows are
   backfilled to reflect their original agent-initiated origin. After
   backfill, the server default is dropped — the application now sets
   this column explicitly at insert time and new rows should not rely
   on a database default.

3. Creates the ``inbound_webhook_token`` table, mirroring
   ``agent_api_token`` but without the ``agent_id`` foreign key — inbound
   webhook tokens are not bound to a registered agent identity.

Both the ``handoff_job`` operations require ``batch_alter_table`` on
SQLite for portability (SQLite cannot alter a column in place or add a
column with a CHECK constraint without a table recreate).

The ``source_requester_type`` enum is created as a native PostgreSQL
enum type via ``sa.Enum(..., name="source_requester_type", native_enum=True)``
and a plain ``sa.Enum`` column on SQLite (stored as TEXT).
"""

from typing import Any, Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a2b3c4d5e6f7"
down_revision: Union[str, Sequence[str], None] = "f1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _id_type() -> Any:
    return sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    """Upgrade schema — nullable source_agent_id + source_requester_type + inbound_webhook_token."""
    bind = op.get_bind()

    # 1. Add source_requester_type column as NOT NULL with a server default
    #    so existing rows are backfilled to 'agent'.
    with op.batch_alter_table("handoff_job", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "source_requester_type",
                sa.Enum(
                    "agent",
                    "webhook",
                    name="source_requester_type",
                    native_enum=bind.dialect.name != "sqlite",
                ),
                nullable=False,
                server_default="agent",
            )
        )

    # 2. Drop the server default for source_requester_type — the application
    #    sets this column explicitly at insert time and should not rely on a
    #    database default going forward.
    with op.batch_alter_table("handoff_job", schema=None) as batch_op:
        batch_op.alter_column(
            "source_requester_type",
            existing_type=sa.Enum(
                "agent",
                "webhook",
                name="source_requester_type",
                native_enum=bind.dialect.name != "sqlite",
            ),
            server_default=None,
        )

    # 3. Make source_agent_id nullable.
    with op.batch_alter_table("handoff_job", schema=None) as batch_op:
        batch_op.alter_column(
            "source_agent_id",
            existing_type=sa.BigInteger(),
            nullable=True,
            existing_server_default=None,
        )

    # 4. Create the inbound_webhook_token table.
    id_type = _id_type()

    op.create_table(
        "inbound_webhook_token",
        sa.Column("id", id_type, autoincrement=True, nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )


def downgrade() -> None:
    """Downgrade schema — drop inbound_webhook_token, restore source_agent_id NOT NULL, drop source_requester_type."""
    bind = op.get_bind()

    # 1. Drop the inbound_webhook_token table.
    op.drop_table("inbound_webhook_token")

    # 2. Restore source_agent_id as NOT NULL. This may fail if rows with NULL
    #    source_agent_id exist; callers must backfill or delete those rows first.
    with op.batch_alter_table("handoff_job", schema=None) as batch_op:
        batch_op.alter_column(
            "source_agent_id",
            existing_type=sa.BigInteger(),
            nullable=False,
            existing_server_default=None,
        )

    # 3. Drop the source_requester_type column and its enum type.
    with op.batch_alter_table("handoff_job", schema=None) as batch_op:
        batch_op.drop_column("source_requester_type")

    if bind.dialect.name != "sqlite":
        sa_enum = sa.Enum(name="source_requester_type")
        sa_enum.drop(bind, checkfirst=True)
