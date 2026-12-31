"""Add user-confirmed medicine name and instruction fields.

Revision ID: 20261230_0002
Revises: 20261230_0001
Create Date: 2026-12-30
"""

from alembic import op
import sqlalchemy as sa

revision = "20261230_0002"
down_revision = "20261230_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "prescription_medicines",
        sa.Column("verified_medicine_name", sa.String(length=250), nullable=True),
    )
    op.add_column(
        "prescription_medicines",
        sa.Column("extracted_additional_instructions", sa.Text(), nullable=True),
    )
    op.add_column(
        "prescription_medicines",
        sa.Column("verified_additional_instructions", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("prescription_medicines", "verified_additional_instructions")
    op.drop_column("prescription_medicines", "extracted_additional_instructions")
    op.drop_column("prescription_medicines", "verified_medicine_name")
