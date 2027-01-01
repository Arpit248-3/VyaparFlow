"""Add rich product catalogue metadata and active/BOM fields."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "products",
        sa.Column(
            "category",
            sa.String(length=40),
            server_default="General",
            nullable=False,
        ),
    )
    op.add_column(
        "products",
        sa.Column(
            "description",
            sa.String(length=400),
            server_default="",
            nullable=False,
        ),
    )
    op.add_column(
        "products",
        sa.Column(
            "lead_time_hours",
            sa.Integer(),
            server_default="12",
            nullable=False,
        ),
    )
    op.add_column(
        "products",
        sa.Column(
            "prep_notes",
            sa.String(length=300),
            server_default="",
            nullable=False,
        ),
    )
    op.add_column("products", sa.Column("variants_json", sa.JSON(), nullable=True))
    op.add_column(
        "products", sa.Column("allergen_matrix_json", sa.JSON(), nullable=True)
    )
    op.add_column(
        "products", sa.Column("customization_options_json", sa.JSON(), nullable=True)
    )
    op.add_column(
        "products",
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
    )


def downgrade():
    op.drop_column("products", "active")
    op.drop_column("products", "customization_options_json")
    op.drop_column("products", "allergen_matrix_json")
    op.drop_column("products", "variants_json")
    op.drop_column("products", "prep_notes")
    op.drop_column("products", "lead_time_hours")
    op.drop_column("products", "description")
    op.drop_column("products", "category")
