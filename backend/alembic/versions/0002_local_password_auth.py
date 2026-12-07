"""Replace google_sub with local password_hash on users table.

Revision ID: 0002_local_password_auth
Revises: 0001_initial_schema
Create Date: 2026-12-07
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0002_local_password_auth"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Drop Google OAuth subject column/index and add scrypt password_hash column."""
    op.drop_index("ix_users_google_sub", table_name="users")
    op.drop_column("users", "google_sub")
    op.add_column(
        "users",
        sa.Column("password_hash", sa.String(255), nullable=False, server_default=""),
    )
    if op.get_bind().dialect.name == "postgresql":
        op.alter_column("users", "password_hash", server_default=None)


def downgrade() -> None:
    """Restore google_sub column/index and drop local password_hash column."""
    op.drop_column("users", "password_hash")
    op.add_column(
        "users",
        sa.Column("google_sub", sa.String(255), nullable=False, server_default=""),
    )
    if op.get_bind().dialect.name == "postgresql":
        op.alter_column("users", "google_sub", server_default=None)
    op.create_index("ix_users_google_sub", "users", ["google_sub"], unique=True)
