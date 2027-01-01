"""Shared request budgets for the public API."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "request_budgets",
        sa.Column("bucket", sa.String(96), primary_key=True),
        sa.Column("expires_at", sa.Integer(), nullable=False),
        sa.Column("used", sa.Integer(), nullable=False),
    )
    op.create_index("ix_request_budgets_expires_at", "request_budgets", ["expires_at"])


def downgrade():
    op.drop_table("request_budgets")
