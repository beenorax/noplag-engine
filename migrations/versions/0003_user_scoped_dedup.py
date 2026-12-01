"""Scope document deduplication to each tenant owner.

Revision ID: 0003
Revises: 0002
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP INDEX uq_documents_tenant_sha256")
    op.execute(
        """
        CREATE UNIQUE INDEX uq_documents_tenant_owner_sha256
        ON documents (tenant_id, owner_user_id, sha256)
        WHERE tenant_id IS NOT NULL AND sha256 IS NOT NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX uq_documents_tenant_owner_sha256")
    op.execute(
        """
        CREATE UNIQUE INDEX uq_documents_tenant_sha256
        ON documents (tenant_id, sha256)
        WHERE tenant_id IS NOT NULL AND sha256 IS NOT NULL
        """
    )
