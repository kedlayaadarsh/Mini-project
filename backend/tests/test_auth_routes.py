import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
from uuid import uuid4

import jwt

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.api.routes import auth as auth_routes
from app.core.config import settings
from app.core.security import create_access_token
from app.database.session import get_db
from app.main import app
from app.models import User


class AuthRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = MagicMock()
        app.dependency_overrides[get_db] = lambda: self.db
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.pop(get_db, None)
        self.client.close()

    def test_registration_returns_201_safe_user_fields(self) -> None:
        user = User(
            id=uuid4(),
            email="person@example.com",
            display_name="Medi User",
            is_active=True,
            created_at=datetime.now(timezone.utc),
            password_hash="must-not-be-returned",
        )
        with patch.object(auth_routes, "register_user", return_value=user):
            response = self.client.post(
                "/api/auth/register",
                json={"email": "person@example.com", "password": "temporary-password", "display_name": "Medi User"},
            )

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body["email"], "person@example.com")
        self.assertEqual(body["display_name"], "Medi User")
        self.assertIn("id", body)
        self.assertIn("is_active", body)
        self.assertIn("created_at", body)
        self.assertNotIn("password_hash", body)

    def test_duplicate_registration_returns_409(self) -> None:
        from app.services.auth_service import DuplicateEmailError

        with patch.object(auth_routes, "register_user", side_effect=DuplicateEmailError("An account with this email already exists")):
            response = self.client.post(
                "/api/auth/register", json={"email": "person@example.com", "password": "temporary-password"}
            )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"], "An account with this email already exists")

    def test_invalid_registration_returns_422(self) -> None:
        response = self.client.post(
            "/api/auth/register", json={"email": "invalid-email", "password": "short"}
        )

        self.assertEqual(response.status_code, 422)

    def test_login_returns_token(self) -> None:
        user = User(id=uuid4(), email="person@example.com", password_hash="not-returned", is_active=True)
        with patch.object(auth_routes, "authenticate_user", return_value=user), patch.object(
            auth_routes, "create_user_token", return_value="temporary-test-token"
        ), patch.object(auth_routes, "ensure_self_patient_profile") as ensure_profile:
            response = self.client.post(
                "/api/auth/login", json={"email": "person@example.com", "password": "temporary-password"}
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"access_token": "temporary-test-token", "token_type": "bearer"})
        ensure_profile.assert_called_once_with(self.db, user)

    def test_incorrect_credentials_return_401_with_bearer_header(self) -> None:
        from app.services.auth_service import AuthenticationError

        with patch.object(auth_routes, "authenticate_user", side_effect=AuthenticationError("Invalid email or password")):
            response = self.client.post(
                "/api/auth/login", json={"email": "person@example.com", "password": "wrong-password"}
            )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")
        self.assertEqual(response.json()["detail"], "Invalid email or password")

    def test_inactive_account_returns_generic_401(self) -> None:
        from app.services.auth_service import AuthenticationError

        with patch.object(auth_routes, "authenticate_user", side_effect=AuthenticationError("Invalid email or password")):
            response = self.client.post(
                "/api/auth/login", json={"email": "person@example.com", "password": "temporary-password"}
            )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")
        self.assertEqual(response.json()["detail"], "Invalid email or password")

    def test_invalid_login_data_returns_422(self) -> None:
        response = self.client.post(
            "/api/auth/login", json={"email": "invalid-email", "password": "temporary-password"}
        )

        self.assertEqual(response.status_code, 422)

    def test_current_user_returns_safe_profile_for_valid_token(self) -> None:
        user = User(
            id=uuid4(),
            email="person@example.com",
            display_name="Medi User",
            is_active=True,
            created_at=datetime.now(timezone.utc),
            password_hash="must-not-be-returned",
        )
        self.db.scalar.return_value = user

        with patch.object(auth_routes, "ensure_self_patient_profile") as ensure_profile:
            response = self.client.get(
                "/api/auth/me",
                headers={"Authorization": f"Bearer {create_access_token(str(user.id))}"},
            )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["id"], str(user.id))
        self.assertEqual(body["email"], user.email)
        self.assertNotIn("password_hash", body)
        ensure_profile.assert_called_once_with(self.db, user)

    def test_current_user_rejects_missing_authorization(self) -> None:
        response = self.client.get("/api/auth/me")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")

    def test_current_user_rejects_invalid_token(self) -> None:
        response = self.client.get("/api/auth/me", headers={"Authorization": "Bearer invalid-token"})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")

    def test_current_user_rejects_expired_token(self) -> None:
        now = datetime.now(timezone.utc)
        token = jwt.encode(
            {"sub": str(uuid4()), "iat": now - timedelta(minutes=2), "exp": now - timedelta(minutes=1)},
            settings.jwt_secret_key.get_secret_value(),
            algorithm=settings.jwt_algorithm,
        )
        response = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")

    def test_current_user_rejects_malformed_token(self) -> None:
        response = self.client.get("/api/auth/me", headers={"Authorization": "Bearer not.a.valid.jwt"})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")

    def test_current_user_rejects_invalid_uuid_subject(self) -> None:
        response = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {create_access_token('not-a-uuid')}"})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")

    def test_current_user_rejects_nonexistent_user(self) -> None:
        self.db.scalar.return_value = None
        response = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {create_access_token(str(uuid4()))}"})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")

    def test_current_user_rejects_inactive_user(self) -> None:
        user = User(id=uuid4(), email="person@example.com", password_hash="not-returned", is_active=False)
        self.db.scalar.return_value = user
        response = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {create_access_token(str(user.id))}"})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")

    def test_current_user_database_failure_returns_generic_500(self) -> None:
        self.db.scalar.side_effect = SQLAlchemyError("sensitive SQL and database diagnostic")
        token = create_access_token(str(uuid4()))

        response = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"detail": "Internal server error"})
        self.assertNotIn("sensitive SQL", response.text)
        self.assertNotIn("database diagnostic", response.text)

    def test_health_endpoint_remains_registered(self) -> None:
        route_pairs = {(route.path, method) for route in app.routes if hasattr(route, "methods") for method in route.methods}

        self.assertIn(("/api/health", "GET"), route_pairs)
