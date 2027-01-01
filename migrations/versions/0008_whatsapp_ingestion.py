"""Add canonical WhatsApp inbound ingestion, customer profiles and channel bindings."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "customers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("phone_normalized", sa.String(length=20), nullable=True),
        sa.Column("external_id", sa.String(length=120), nullable=True),
        sa.Column("dietary_notes", sa.String(length=250), nullable=False),
        sa.Column("allergen_notes", sa.String(length=250), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "id"),
    )
    op.create_index(op.f("ix_customers_workspace_id"), "customers", ["workspace_id"], unique=False)
    op.create_index("ix_customers_workspace_phone", "customers", ["workspace_id", "phone_normalized"], unique=False)
    op.create_index("ix_customers_workspace_external", "customers", ["workspace_id", "external_id"], unique=False)

    op.create_table(
        "workspace_channels",
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("meta_phone_number_id", sa.String(length=64), nullable=True),
        sa.Column("waha_session", sa.String(length=64), nullable=True),
        sa.Column("webhook_active", sa.Boolean(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("workspace_id"),
    )

    op.create_table(
        "whatsapp_inbound_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=24), nullable=False),
        sa.Column("external_message_id", sa.String(length=128), nullable=False),
        sa.Column("sender_phone_normalized", sa.String(length=20), nullable=True),
        sa.Column("sender_external_id", sa.String(length=120), nullable=True),
        sa.Column("sender_display_name", sa.String(length=120), nullable=False),
        sa.Column("message_type", sa.String(length=16), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("transcript_text", sa.Text(), nullable=True),
        sa.Column("media_mime_type", sa.String(length=64), nullable=True),
        sa.Column("media_local_path", sa.String(length=255), nullable=True),
        sa.Column("received_at_ist", sa.String(length=35), nullable=False),
        sa.Column("processing_status", sa.String(length=24), nullable=False),
        sa.Column("linked_customer_id", sa.String(length=36), nullable=True),
        sa.Column("linked_thread_id", sa.String(length=36), nullable=True),
        sa.Column("linked_proposal_id", sa.String(length=36), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "provider IN ('meta_cloud_api','chat_export','waha_dev_bridge')",
            name="wa_provider",
        ),
        sa.CheckConstraint(
            "processing_status IN ('queued','transcribed','proposal_ready','clarification_needed','duplicate_ignored','failed')",
            name="wa_status",
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.ForeignKeyConstraint(
            ["workspace_id", "linked_customer_id"],
            ["customers.workspace_id", "customers.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "linked_thread_id"],
            ["threads.workspace_id", "threads.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "linked_proposal_id"],
            ["proposals.workspace_id", "proposals.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "provider", "external_message_id"),
    )
    op.create_index(
        op.f("ix_whatsapp_inbound_events_workspace_id"),
        "whatsapp_inbound_events",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        "ix_wa_events_workspace_status",
        "whatsapp_inbound_events",
        ["workspace_id", "processing_status"],
        unique=False,
    )


def downgrade():
    op.drop_index("ix_wa_events_workspace_status", table_name="whatsapp_inbound_events")
    op.drop_index(op.f("ix_whatsapp_inbound_events_workspace_id"), table_name="whatsapp_inbound_events")
    op.drop_table("whatsapp_inbound_events")
    op.drop_table("workspace_channels")
    op.drop_index("ix_customers_workspace_external", table_name="customers")
    op.drop_index("ix_customers_workspace_phone", table_name="customers")
    op.drop_index(op.f("ix_customers_workspace_id"), table_name="customers")
    op.drop_table("customers")
