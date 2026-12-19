from sqlalchemy import Connection, inspect


def migrate_users(connection: Connection) -> None:
    """Adds email and preserves existing password hashes in legacy auth databases."""
    inspector = inspect(connection)
    columns = {column["name"] for column in inspector.get_columns("users")}
    if "password" in columns and "hash_password" not in columns:
        connection.exec_driver_sql(
            "ALTER TABLE users RENAME COLUMN password TO hash_password"
        )
    if "email" not in columns:
        connection.exec_driver_sql("ALTER TABLE users ADD COLUMN email VARCHAR(256)")
    if not any(
        constraint["column_names"] == ["email"]
        for constraint in inspector.get_unique_constraints("users")
    ):
        connection.exec_driver_sql(
            "ALTER TABLE users ADD CONSTRAINT uq_users_email UNIQUE (email)"
        )
