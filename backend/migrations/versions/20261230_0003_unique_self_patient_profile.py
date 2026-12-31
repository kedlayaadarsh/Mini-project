"""Allow one self patient profile per user.

Revision ID: 20261230_0003
Revises: 20261230_0002
Create Date: 2026-12-30
"""

from alembic import op
import sqlalchemy as sa

revision = "20261230_0003"
down_revision = "20261230_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "uq_patient_profiles_self_owner",
        "patient_profiles",
        ["owner_user_id"],
        unique=True,
        postgresql_where=sa.text("relationship_label = 'self'"),
    )


def downgrade() -> None:
    op.drop_index("uq_patient_profiles_self_owner", table_name="patient_profiles")
