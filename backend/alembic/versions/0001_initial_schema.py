"""Initial ALUMNX AI schema (non-destructive create_all with checkfirst=True)

Revision ID: 0001_initial_schema
Revises: 
Create Date: 2026-12-29
"""
from alembic import op

from app.core.database import Base
import app.models  # noqa: F401

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)


def downgrade() -> None:
    # Intentionally non-destructive: never drop user tables in downgrade.
    pass
