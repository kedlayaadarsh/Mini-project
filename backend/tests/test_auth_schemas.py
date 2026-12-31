import unittest
from datetime import datetime, timezone
from uuid import uuid4

from pydantic import ValidationError

from app.schemas.auth import TokenResponse, UserLogin, UserRegister, UserResponse


class AuthSchemaTests(unittest.TestCase):
    def test_valid_registration_normalizes_email(self) -> None:
        registration = UserRegister(
            email="  Person@Example.COM  ",
            password="temporary-password",
        )

        self.assertEqual(registration.email, "person@example.com")
        self.assertIsNone(registration.display_name)

    def test_invalid_email_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            UserRegister(email="not-an-email", password="temporary-password")

    def test_short_password_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            UserRegister(email="person@example.com", password="short")

    def test_display_name_is_optional(self) -> None:
        self.assertIsNone(UserRegister(email="person@example.com", password="temporary-password").display_name)
        self.assertEqual(
            UserRegister(email="person@example.com", password="temporary-password", display_name="Medi User").display_name,
            "Medi User",
        )

    def test_user_response_does_not_include_password_hash(self) -> None:
        response = UserResponse.model_validate(
            {
                "id": uuid4(),
                "email": "person@example.com",
                "display_name": None,
                "is_active": True,
                "created_at": datetime.now(timezone.utc),
                "password_hash": "must-not-be-returned",
            }
        )

        self.assertNotIn("password_hash", response.model_dump())

    def test_token_response_defaults_to_bearer(self) -> None:
        response = TokenResponse(access_token="temporary-test-token")

        self.assertEqual(response.token_type, "bearer")

    def test_login_normalizes_email(self) -> None:
        login = UserLogin(email=" Person@Example.COM ", password="temporary")

        self.assertEqual(login.email, "person@example.com")


if __name__ == "__main__":
    unittest.main()
