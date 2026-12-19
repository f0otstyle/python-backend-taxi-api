"""Install account binding and business constraints on existing service databases."""

from alembic import context, op


revision = "0001_service_constraints"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    service = context.config.attributes["service"]
    connection = op.get_bind()
    if service == "auth":
        from migrations import migrate_users
        migrate_users(connection)
    elif service == "driver":
        from migrations import migrate_driver_identity
        migrate_driver_identity(connection)
    elif service == "order":
        connection.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_order_active_driver "
            "ON order_taxi (driver_id) "
            "WHERE driver_id IS NOT NULL AND status IN ('accepted', 'in_progress')"
        )
    elif service == "payment":
        from migrations import migrate_payments
        migrate_payments(connection)
    elif service == "ride":
        from migrations import upgrade_schema
        upgrade_schema(connection)


def downgrade():
    raise NotImplementedError("This revision adopts constraints from existing service schemas")
