from sqlalchemy import Connection, inspect


def migrate_driver_identity(connection: Connection) -> None:
    """Adds account binding and uniqueness to existing driver schemas."""
    connection.exec_driver_sql(
        "ALTER TABLE drivers ADD COLUMN IF NOT EXISTS auth_user_id integer"
    )
    inspector = inspect(connection)
    if not any(
        constraint["column_names"] == ["auth_user_id"]
        for constraint in inspector.get_unique_constraints("drivers")
    ):
        connection.exec_driver_sql(
            "ALTER TABLE drivers ADD CONSTRAINT uq_drivers_auth_user_id "
            "UNIQUE (auth_user_id)"
        )
    if not any(
        set(constraint["column_names"]) == {"order_id", "driver_id"}
        for constraint in inspector.get_unique_constraints("offer_ride")
    ):
        connection.exec_driver_sql(
            "ALTER TABLE offer_ride ADD CONSTRAINT uq_driver_offer_order "
            "UNIQUE (order_id, driver_id)"
        )
