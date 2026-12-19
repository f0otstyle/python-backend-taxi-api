"""Track age of pending outbox messages."""

from alembic import context, op


revision = "0002_outbox_age"
down_revision = "0001_service_constraints"
branch_labels = None
depends_on = None


def upgrade():
    if context.config.attributes["service"] == "auth":
        return
    op.execute(
        "ALTER TABLE outbox ADD COLUMN IF NOT EXISTS "
        "created_at timestamptz NOT NULL DEFAULT now()"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_outbox_pending_age "
        "ON outbox (created_at) WHERE published IS FALSE"
    )


def downgrade():
    if context.config.attributes["service"] != "auth":
        op.drop_index("ix_outbox_pending_age", table_name="outbox")
        op.drop_column("outbox", "created_at")
