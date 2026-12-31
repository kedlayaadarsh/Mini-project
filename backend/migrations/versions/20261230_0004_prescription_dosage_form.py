"""Keep extracted and user-confirmed dosage forms separately."""

from alembic import op
import sqlalchemy as sa

revision = "20261230_0004"
down_revision = "20261230_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "prescription_medicines",
        sa.Column("extracted_dosage_form", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "prescription_medicines",
        sa.Column("verified_dosage_form", sa.String(length=100), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("prescription_medicines", "verified_dosage_form")
    op.drop_column("prescription_medicines", "extracted_dosage_form")
