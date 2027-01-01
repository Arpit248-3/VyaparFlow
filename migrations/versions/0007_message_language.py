"""Persist the optional customer language override with its message."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("turns", sa.Column("language", sa.String(8), nullable=True))


def downgrade():
    op.drop_column("turns", "language")
