from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import HealthcareFacility, PatientProfile


def ensure_facility_belongs_to_profile_owner(
    db: Session,
    *,
    facility_id: UUID,
    patient_profile_id: UUID,
) -> None:
    """Reject record links to facilities bookmarked by another user."""
    owns_bookmark = db.scalar(
        select(HealthcareFacility.id)
        .join(PatientProfile, PatientProfile.owner_user_id == HealthcareFacility.bookmarked_by_user_id)
        .where(
            HealthcareFacility.id == facility_id,
            PatientProfile.id == patient_profile_id,
        )
    )
    if owns_bookmark is None:
        raise ValueError("Facility is not bookmarked by the patient profile owner")
