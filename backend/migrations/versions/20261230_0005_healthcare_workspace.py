"""Appointments and healthcare document metadata for workspace modules."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261230_0005"
down_revision = "20261230_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "appointments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("facility_name", sa.String(250), nullable=False),
        sa.Column("doctor_name", sa.String(200)),
        sa.Column("appointment_date", sa.Date(), nullable=False),
        sa.Column("appointment_time", sa.Time(), nullable=False),
        sa.Column("address", sa.Text()),
        sa.Column("visit_purpose", sa.String(500)),
        sa.Column("notes", sa.Text()),
        sa.Column("status", sa.String(20), server_default=sa.text("'scheduled'"), nullable=False),
        sa.Column("reminder_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE", name="fk_appointments_user_id_users"),
        sa.CheckConstraint("status IN ('scheduled', 'completed', 'cancelled')", name="ck_appointments_status"),
    )
    op.create_index("ix_appointments_user_date_time", "appointments", ["user_id", "appointment_date", "appointment_time"])
    op.add_column("reminders", sa.Column("notes", sa.Text(), nullable=True))
    op.add_column("reminder_logs", sa.Column("notes", sa.Text(), nullable=True))
    op.add_column("healthcare_documents", sa.Column("title", sa.String(250), nullable=True))
    op.add_column("healthcare_documents", sa.Column("facility_name", sa.String(250), nullable=True))
    op.add_column("healthcare_documents", sa.Column("visit_date", sa.Date(), nullable=True))
    op.add_column("healthcare_documents", sa.Column("appointment_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_healthcare_documents_appointment_id_appointments",
        "healthcare_documents",
        "appointments",
        ["appointment_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_healthcare_documents_appointment_id", "healthcare_documents", ["appointment_id"])


def downgrade() -> None:
    op.drop_index("ix_healthcare_documents_appointment_id", table_name="healthcare_documents")
    op.drop_constraint("fk_healthcare_documents_appointment_id_appointments", "healthcare_documents", type_="foreignkey")
    op.drop_column("healthcare_documents", "appointment_id")
    op.drop_column("healthcare_documents", "visit_date")
    op.drop_column("healthcare_documents", "facility_name")
    op.drop_column("healthcare_documents", "title")
    op.drop_column("reminder_logs", "notes")
    op.drop_column("reminders", "notes")
    op.drop_index("ix_appointments_user_date_time", table_name="appointments")
    op.drop_table("appointments")
