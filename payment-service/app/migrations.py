from sqlalchemy import Connection, text


CONSTRAINTS = (
    ("payments", "uq_payments_order", "UNIQUE (order_id)"),
    ("payments", "ck_payments_positive_amount", "CHECK (amount > 0 AND amount < 100000000)"),
    (
        "balance_client",
        "ck_client_balance_nonnegative",
        "CHECK (balance >= 0 AND balance < 100000000)",
    ),
    (
        "balance_driver",
        "ck_driver_balance_nonnegative",
        "CHECK (balance >= 0 AND balance < 100000000)",
    ),
)


def migrate_payments(conn: Connection) -> None:
    """Add the payment constraints to databases created by earlier releases."""
    existence = text("""
        SELECT EXISTS (
            SELECT 1 FROM pg_constraint
            WHERE conrelid = to_regclass(:table_name) AND conname = :constraint_name
        )
    """)
    for table, constraint, definition in CONSTRAINTS:
        installed = conn.scalar(existence, {"table_name": table, "constraint_name": constraint})
        if not installed:
            conn.exec_driver_sql(f"ALTER TABLE {table} ADD CONSTRAINT {constraint} {definition}")
