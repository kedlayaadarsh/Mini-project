from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.auth import router as auth_router
from app.api.routes.appointments import router as appointments_router
from app.api.routes.documents import router as documents_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.nearby import router as nearby_router
from app.api.routes.profile import router as profile_router
from app.api.routes.reminders import router as reminders_router
from app.api.routes.health_records import router as health_records_router
from app.api.routes.health import router as health_router
from app.api.routes.patients import router as patients_router
from app.api.routes.prescriptions import router as prescriptions_router
from app.core.config import settings

app = FastAPI(title="Medi AI API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(patients_router, prefix="/api")
app.include_router(prescriptions_router, prefix="/api")
app.include_router(reminders_router, prefix="/api")
app.include_router(appointments_router, prefix="/api")
app.include_router(documents_router, prefix="/api")
app.include_router(nearby_router, prefix="/api")
app.include_router(health_records_router, prefix="/api")
app.include_router(profile_router, prefix="/api")
app.include_router(dashboard_router, prefix="/api")
