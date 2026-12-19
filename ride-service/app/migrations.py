from sqlalchemy import Connection


def upgrade_schema(connection: Connection) -> None:
    """Adds the ride invariant to databases created before it was declared."""
    connection.exec_driver_sql("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conrelid = 'rides'::regclass
                  AND conname = 'uq_rides_order_id'
            ) THEN
                ALTER TABLE rides ADD CONSTRAINT uq_rides_order_id UNIQUE (order_id);
            END IF;
        END;
        $$;
    """)
