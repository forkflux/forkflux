"""Add TargetRole.is_deleted soft-delete column, partial unique index, drop AgentIdentity.tool_family,
and add AgentIdentity.is_deleted

Revision ID: f1a2b3c4d5e6
Revises: fix_sqlite_job_status
Create Date: 2026-08-06 19:30:00.000000+00:00

This migration:

1. Introduces soft-delete semantics for ``target_role``:
   a. Adds a NOT NULL ``is_deleted`` boolean (default ``false``).
   b. Drops the table-level ``UNIQUE`` constraint on ``role_key``.
   c. Creates a partial unique index ``uq_target_role_role_key_active``
      that enforces ``role_key`` uniqueness only among active rows
      (``WHERE is_deleted = false``).
2. Drops the ``tool_family`` column from ``agent_identity``. The column was
   always nullable and is no longer used by the application.
3. Adds a NOT NULL ``is_deleted`` boolean (default ``false``) to
   ``agent_identity`` to support soft-delete semantics for agents. No index
   is created: ``agent_identity`` has no unique natural key (unlike
   ``target_role.role_key``), so there is no uniqueness constraint to
   enforce among active rows.

Dropping the table-level ``UNIQUE`` constraint requires
``batch_alter_table`` on SQLite (SQLite cannot drop an inline ``UNIQUE``
constraint without recreating the table) and ``op.drop_constraint`` on
PostgreSQL. Dropping ``tool_family`` also uses ``batch_alter_table`` for
SQLite portability (SQLite cannot drop a column without a table recreate).

The ``is_deleted = false`` predicate is dialect-portable: PostgreSQL accepts
the ``false`` literal, and SQLite (>= 3.23, far older than Python's bundled
build) accepts ``false`` and stores ``Boolean`` as ``0``/``1``.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "fix_sqlite_job_status"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Name of the partial unique index that enforces role_key uniqueness among
# non-deleted rows. Kept in sync with the Index declared on TargetRole.
_PARTIAL_UNIQUE_INDEX = "uq_target_role_role_key_active"

# Auto-generated table-level unique constraint name for role_key on
# PostgreSQL (``<table>_<column>_key``). Reflected back out for SQLite via
# MetaData to drop it during the batch recreate.
_PG_ROLE_KEY_CONSTRAINT = "target_role_role_key_key"


def upgrade() -> None:
    """Upgrade schema — soft-delete support for target_role and drop tool_family."""
    bind = op.get_bind()

    # 1. Add the is_deleted column with a server-side default so existing
    #    rows backfill to ``false`` while the column stays NOT NULL.
    op.add_column(
        "target_role",
        sa.Column(
            "is_deleted",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )

    # 2. Drop the table-level UNIQUE constraint on role_key (dialect-aware).
    if bind.dialect.name == "sqlite":
        # SQLite cannot drop an inline UNIQUE constraint without recreating
        # the table. Reflect the existing table, strip the role_key unique
        # constraint, and recreate. The partial unique index is added after.
        metadata = sa.MetaData()
        metadata.reflect(bind, only=["target_role"])
        target_role_table = metadata.tables["target_role"]

        target_role_table.constraints = {
            c
            for c in target_role_table.constraints
            if not (isinstance(c, sa.UniqueConstraint) and _has_column(c, "role_key"))
        }

        with op.batch_alter_table(
            "target_role",
            copy_from=target_role_table,
            recreate="always",
        ):
            # No-op Alter operations preserve the reflected structure; the
            # constraint removal above is what changes the recreated table.
            pass
    else:
        op.drop_constraint(_PG_ROLE_KEY_CONSTRAINT, "target_role", type_="unique")

    # 3. Create the partial unique index (UNIQUE role_key WHERE is_deleted = false).
    op.create_index(
        _PARTIAL_UNIQUE_INDEX,
        "target_role",
        ["role_key"],
        unique=True,
        postgresql_where=sa.text("is_deleted = false"),
        sqlite_where=sa.text("is_deleted = false"),
    )

    # 4. Drop the now-unused ``tool_family`` column from ``agent_identity``
    #    and add the ``is_deleted`` soft-delete column. ``batch_alter_table``
    #    handles SQLite (which cannot drop a column without recreating the
    #    table) and is a no-op batch on PostgreSQL. The server-side default
    #    backfills existing rows to ``false`` while the column stays NOT NULL.
    with op.batch_alter_table("agent_identity") as batch_op:
        batch_op.drop_column("tool_family")
        batch_op.add_column(
            sa.Column(
                "is_deleted",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            ),
        )


def downgrade() -> None:
    """Downgrade schema — revert soft-delete support and restore tool_family."""
    bind = op.get_bind()

    # Restore the ``tool_family`` column and drop the ``is_deleted`` column so
    # the agent_identity schema matches its pre-migration shape before
    # reverting the target_role work.
    with op.batch_alter_table("agent_identity") as batch_op:
        batch_op.add_column(sa.Column("tool_family", sa.Text(), nullable=True))
        batch_op.drop_column("is_deleted")

    op.drop_index(_PARTIAL_UNIQUE_INDEX, table_name="target_role")

    if bind.dialect.name == "sqlite":
        metadata = sa.MetaData()
        metadata.reflect(bind, only=["target_role"])
        target_role_table = metadata.tables["target_role"]

        with op.batch_alter_table(
            "target_role",
            copy_from=target_role_table,
            recreate="always",
        ) as batch_op:
            batch_op.create_unique_constraint("target_role_role_key_key", ["role_key"])
    else:
        op.create_unique_constraint(_PG_ROLE_KEY_CONSTRAINT, "target_role", ["role_key"])

    op.drop_column("target_role", "is_deleted")


def _has_column(constraint: sa.UniqueConstraint, column_name: str) -> bool:
    """Return True if *constraint* contains a column named *column_name*."""
    return any(getattr(col, "name", None) == column_name for col in constraint.columns)
