"""Add composite query indexes for scalable workspace queries."""

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "ix_proposals_workspace_status_created",
        "proposals",
        ["workspace_id", "status", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_orders_workspace_stage_pickup",
        "orders",
        ["workspace_id", "stage", "pickup"],
        unique=False,
    )
    op.create_index(
        "ix_actions_workspace_created",
        "actions",
        ["workspace_id", "created_at"],
        unique=False,
    )


def downgrade():
    op.drop_index("ix_actions_workspace_created", table_name="actions")
    op.drop_index("ix_orders_workspace_stage_pickup", table_name="orders")
    op.drop_index("ix_proposals_workspace_status_created", table_name="proposals")
