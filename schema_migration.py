import asyncio
import os
from pathlib import Path


def _upgrade(connection, metadata, service: str):
    from alembic import command
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.script import ScriptDirectory

    config = Config()
    config.set_main_option("script_location", str(Path(__file__).with_name("db_revisions")))
    config.attributes.update(connection=connection, service=service)

    auto_migrate = os.getenv("AUTO_MIGRATE_SCHEMA", "true").casefold()
    if auto_migrate == "false":
        heads = MigrationContext.configure(connection).get_current_heads()
        if set(heads) != set(ScriptDirectory.from_config(config).get_heads()):
            raise RuntimeError(f"Run the schema migration for {service} before startup")
        return
    if auto_migrate != "true":
        raise ValueError("AUTO_MIGRATE_SCHEMA must be true or false")

    connection.exec_driver_sql("SELECT pg_advisory_xact_lock(47010, 1)")
    metadata.create_all(connection)
    command.upgrade(config, "head")


async def migrate_database(engine, metadata, service: str):
    async with engine.begin() as connection:
        await connection.run_sync(_upgrade, metadata, service)


if __name__ == "__main__":
    from database import create_tables, engine

    async def main():
        try:
            await create_tables()
        finally:
            await engine.dispose()

    asyncio.run(main())
