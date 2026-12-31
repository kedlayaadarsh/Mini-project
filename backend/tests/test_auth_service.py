import unittest
from types import SimpleNamespace
from typing import get_type_hints
from unittest.mock import MagicMock, patch
from uuid import uuid4

from sqlalchemy.exc import IntegrityError

from app.core.security import hash_password
from app.models import User
from app.services.auth_service import (
    AuthenticationError,
    DuplicateEmailError,
    authenticate_user,
    create_user_token,
    _DUMMY_PASSWORD_HASH,
    register_user,
)


class AuthServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = MagicMock()

    def test_successful_registration(self) -> None:
        registration = SimpleNamespace(
            email="  Person@Example.COM ",
            password="temporary-registration-password",
            display_name="Medi User",
        )
        self.db.scalar.return_value = None

        def refresh(user: User) -> None:
            user.id = uuid4()

        self.db.refresh.side_effect = refresh
        user = register_user(self.db, registration)

        self.assertEqual(user.email, "person@example.com")
        self.assertNotEqual(user.password_hash, registration.password)
        self.assertTrue(user.password_hash.startswith("$argon2id$"))
        self.assertEqual(self.db.add.call_count, 2)
        profile = self.db.add.call_args_list[1].args[0]
        self.assertIs(profile.owner, user)
        self.assertEqual(profile.display_name, "Medi User")
        self.assertEqual(profile.relationship_label, "self")
        self.assertIsNone(profile.date_of_birth)
        self.db.commit.assert_called_once_with()
        self.db.refresh.assert_called_once_with(user)
        self.db.rollback.assert_not_called()

    def test_duplicate_email_rejected_case_insensitively(self) -> None:
        registration = SimpleNamespace(
            email="PERSON@example.com", password="temporary-registration-password", display_name=None
        )
        self.db.scalar.return_value = User(email="person@example.com", password_hash="unused")

        with self.assertRaises(DuplicateEmailError):
            register_user(self.db, registration)

        statement = self.db.scalar.call_args.args[0]
        self.assertIn("person@example.com", statement.compile().params.values())
        self.db.add.assert_not_called()
        self.db.commit.assert_not_called()


    def test_integrity_error_for_email_index_becomes_duplicate_error_and_rolls_back(self) -> None:
        driver_error = SimpleNamespace(
            sqlstate="23505",
            diag=SimpleNamespace(constraint_name="uq_users_email_lower"),
        )
        self.db.scalar.return_value = None
        self.db.commit.side_effect = IntegrityError("insert", {}, driver_error)
        registration = SimpleNamespace(
            email="person@example.com", password="temporary-registration-password", display_name=None
        )

        with self.assertRaises(DuplicateEmailError):
            register_user(self.db, registration)

        self.db.rollback.assert_called_once_with()

    def test_unrelated_integrity_error_is_reraised_and_rolls_back(self) -> None:
        driver_error = SimpleNamespace(
            sqlstate="23503",
            diag=SimpleNamespace(constraint_name="unrelated_foreign_key"),
        )
        integrity_error = IntegrityError("insert", {}, driver_error)
        self.db.scalar.return_value = None
        self.db.commit.side_effect = integrity_error
        registration = SimpleNamespace(
            email="person@example.com", password="temporary-registration-password", display_name=None
        )

        with self.assertRaises(IntegrityError) as raised:
            register_user(self.db, registration)

        self.assertIs(raised.exception, integrity_error)
        self.db.rollback.assert_called_once_with()

    def test_unrelated_unique_integrity_error_is_reraised_and_rolls_back(self) -> None:
        driver_error = SimpleNamespace(
            sqlstate="23505",
            diag=SimpleNamespace(constraint_name="uq_unrelated_field"),
        )
        integrity_error = IntegrityError("insert", {}, driver_error)
        self.db.scalar.return_value = None
        self.db.commit.side_effect = integrity_error
        registration = SimpleNamespace(
            email="person@example.com", password="temporary-registration-password", display_name=None
        )

        with self.assertRaises(IntegrityError) as raised:
            register_user(self.db, registration)

        self.assertIs(raised.exception, integrity_error)
        self.db.rollback.assert_called_once_with()

    def test_refresh_failure_after_commit_does_not_attempt_rollback(self) -> None:
        registration = SimpleNamespace(
            email="person@example.com", password="temporary-registration-password", display_name=None
        )
        self.db.scalar.return_value = None
        self.db.refresh.side_effect = RuntimeError("refresh failed")

        with self.assertRaisesRegex(RuntimeError, "refresh failed"):
            register_user(self.db, registration)

        self.db.commit.assert_called_once_with()
        self.db.rollback.assert_not_called()

    def test_register_user_runtime_type_hints_resolve(self) -> None:
        hints = get_type_hints(register_user)

        self.assertEqual(hints["user_data"].__name__, "UserRegister")

    def test_successful_authentication(self) -> None:
        user = User(
            email="person@example.com",
            password_hash=hash_password("temporary-auth-password"),
            is_active=True,
        )
        self.db.scalar.return_value = user

        authenticated = authenticate_user(self.db, " PERSON@EXAMPLE.COM ", "temporary-auth-password")

        self.assertIs(authenticated, user)


    def test_unknown_email_still_runs_dummy_password_verification(self) -> None:
        self.db.scalar.return_value = None

        with patch("app.services.auth_service.verify_password", return_value=False) as verify:
            with self.assertRaises(AuthenticationError):
                authenticate_user(self.db, "unknown@example.com", "temporary-password")

        verify.assert_called_once_with("temporary-password", _DUMMY_PASSWORD_HASH)

    def test_known_email_runs_password_verification(self) -> None:
        user = User(
            email="person@example.com",
            password_hash="stored-test-hash",
            is_active=True,
        )
        self.db.scalar.return_value = user

        with patch("app.services.auth_service.verify_password", return_value=True) as verify:
            authenticated = authenticate_user(self.db, "person@example.com", "temporary-password")

        self.assertIs(authenticated, user)
        verify.assert_called_once_with("temporary-password", "stored-test-hash")

    def test_incorrect_password_rejected(self) -> None:
        self.db.scalar.return_value = User(
            email="person@example.com",
            password_hash=hash_password("different-temporary-password"),
            is_active=True,
        )

        with self.assertRaisesRegex(AuthenticationError, "Invalid email or password"):
            authenticate_user(self.db, "person@example.com", "temporary-wrong-password")

    def test_unknown_email_rejected_generically(self) -> None:
        self.db.scalar.return_value = None

        with self.assertRaisesRegex(AuthenticationError, "Invalid email or password"):
            authenticate_user(self.db, "unknown@example.com", "temporary-password")

    def test_inactive_account_rejected_generically(self) -> None:
        self.db.scalar.return_value = User(
            email="person@example.com",
            password_hash=hash_password("temporary-auth-password"),
            is_active=False,
        )

        with self.assertRaisesRegex(AuthenticationError, "Invalid email or password"):
            authenticate_user(self.db, "person@example.com", "temporary-auth-password")

    def test_token_creation_uses_user_uuid_subject(self) -> None:
        user_id = uuid4()
        user = User(id=user_id, email="person@example.com", password_hash="not-used")

        with patch("app.services.auth_service.create_access_token", return_value="test-access-token") as create_token:
            token = create_user_token(user)

        self.assertEqual(token, "test-access-token")
        create_token.assert_called_once_with(str(user_id))


if __name__ == "__main__":
    unittest.main()
