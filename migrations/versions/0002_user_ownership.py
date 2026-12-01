"""Add per-user ownership to documents and checks.

Revision ID: 0002
Revises: 0001
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Nullable so existing records remain intact and unassigned.
    op.add_column(
        "documents",
        sa.Column("owner_user_id", sa.Text(), nullable=True),
    )
    op.add_column(
        "checks",
        sa.Column("owner_user_id", sa.Text(), nullable=True),
    )

    op.create_index(
        "ix_documents_tenant_owner_created",
        "documents",
        ["tenant_id", "owner_user_id", "created_at"],
    )
    op.create_index(
        "ix_checks_tenant_owner_created",
        "checks",
        ["tenant_id", "owner_user_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_checks_tenant_owner_created", table_name="checks")
    op.drop_index("ix_documents_tenant_owner_created", table_name="documents")
    op.drop_column("checks", "owner_user_id")
    op.drop_column("documents", "owner_user_id")
