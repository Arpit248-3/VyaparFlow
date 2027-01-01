"""Add workspace-scoped public numbers and preserve the original validated request."""
import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

MAPPINGS = (("products", "sku", "dish_id"), ("orders", "id", "order_number"))


def upgrade():
    for table, key, field in MAPPINGS:
        op.add_column(table, sa.Column(field, sa.Integer(), nullable=True))
        # Rank once. Future inserts have their own immutable numbers.
        op.execute(sa.text(f"""
            WITH numbered AS (
                SELECT workspace_id, {key},
                    row_number() OVER (PARTITION BY workspace_id ORDER BY {key}) AS num
                FROM {table}
            )
            UPDATE {table} SET {field} = (
                SELECT num FROM numbered n
                WHERE n.workspace_id = {table}.workspace_id AND n.{key} = {table}.{key}
            )
        """))
        if op.get_bind().dialect.name == "postgresql":
            op.alter_column(table, field, nullable=False)
        op.create_index(f"uq_{table}_{field}", table, ["workspace_id", field], unique=True)
    op.add_column("turns", sa.Column("qumi_proposal", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("turns", "qumi_proposal")
    for table, _, field in MAPPINGS:
        op.drop_index(f"uq_{table}_{field}", table_name=table)
        op.drop_column(table, field)
