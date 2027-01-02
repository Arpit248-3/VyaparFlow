"""Require public order and product numbers on SQLite."""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def set_sqlite_nullability(nullable):
    if op.get_bind().dialect.name != "sqlite":
        return

    # Alembic copies and replaces each table. Disable foreign-key enforcement
    # on this connection only, then check all references before committing.
    with op.get_context().autocommit_block():
        connection = op.get_bind()
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        try:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            for table, column in (("products", "dish_id"), ("orders", "order_number")):
                with op.batch_alter_table(table) as batch:
                    batch.alter_column(column, existing_type=sa.Integer(), nullable=nullable)
            if connection.exec_driver_sql("PRAGMA foreign_key_check").first() is not None:
                raise RuntimeError("Public number migration would leave invalid foreign keys.")
            connection.exec_driver_sql("COMMIT")
        finally:
            if connection.connection.driver_connection.in_transaction:
                connection.exec_driver_sql("ROLLBACK")
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")


def upgrade():
    set_sqlite_nullability(False)


def downgrade():
    set_sqlite_nullability(True)
