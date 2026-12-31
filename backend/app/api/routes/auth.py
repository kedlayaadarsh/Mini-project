"""Registration and login routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.database.session import get_db
from app.schemas.auth import TokenResponse, UserLogin, UserRegister, UserResponse
from app.models import User
from app.services.auth_service import (
    AuthenticationError,
    DuplicateEmailError,
    authenticate_user,
    create_user_token,
    register_user,
)
from app.services.patient_service import ensure_self_patient_profile

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(data: UserRegister, db: Session = Depends(get_db)) -> UserResponse:
    try:
        return register_user(db, data)
    except DuplicateEmailError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
)
def login(data: UserLogin, db: Session = Depends(get_db)) -> TokenResponse:
    try:
        user = authenticate_user(db, data.email, data.password)
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    try:
        ensure_self_patient_profile(db, user)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None

    return TokenResponse(access_token=create_user_token(user))


@router.get("/me", response_model=UserResponse)
def get_me(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    try:
        ensure_self_patient_profile(db, current_user)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None
    return current_user
