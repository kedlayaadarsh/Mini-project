import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import jwt
from pydantic import SecretStr

from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)

_TEST_SECRET = SecretStr("unit-test-only-secret-that-is-at-least-32-bytes")
_TEST_SETTINGS = SimpleNamespace(
    jwt_secret_key=_TEST_SECRET,
    jwt_algorithm="HS256",
    access_token_expire_minutes=30,
)


class PasswordSecurityTests(unittest.TestCase):
    def test_hash_verify_and_reject_invalid_inputs(self) -> None:
        temporary_password = "temporary-password-for-unit-test-only"
        password_hash = hash_password(temporary_password)

        self.assertNotEqual(password_hash, temporary_password)
        self.assertTrue(password_hash.startswith("$argon2id$"))
        self.assertTrue(verify_password(temporary_password, password_hash))
        self.assertFalse(verify_password("incorrect-temporary-password", password_hash))
        self.assertFalse(verify_password(temporary_password, "not-an-argon2-hash"))
        self.assertFalse(verify_password(temporary_password, "$argon2id$malformed"))


class AccessTokenTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings_patch = patch("app.core.security.settings", _TEST_SETTINGS)
        self.settings_patch.start()
        self.addCleanup(self.settings_patch.stop)

    def test_creates_token_with_expected_claims(self) -> None:
        token = create_access_token("test-user-uuid")
        claims = jwt.decode(token, _TEST_SECRET.get_secret_value(), algorithms=["HS256"])

        self.assertEqual(claims["sub"], "test-user-uuid")
        self.assertIn("iat", claims)
        self.assertIn("exp", claims)
        self.assertGreater(claims["exp"], claims["iat"])

    def test_decodes_valid_token(self) -> None:
        token = create_access_token("test-user-uuid")

        claims = decode_access_token(token)

        self.assertEqual(claims["sub"], "test-user-uuid")

    def test_rejects_expired_token(self) -> None:
        now = datetime.now(timezone.utc)
        token = jwt.encode(
            {"sub": "test-user-uuid", "iat": now - timedelta(minutes=2), "exp": now - timedelta(minutes=1)},
            _TEST_SECRET.get_secret_value(),
            algorithm="HS256",
        )

        with self.assertRaisesRegex(ValueError, "Invalid or expired access token"):
            decode_access_token(token)

    def test_rejects_invalid_signature(self) -> None:
        token = jwt.encode(
            {"sub": "test-user-uuid", "iat": datetime.now(timezone.utc), "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
            "different-unit-test-secret-that-is-also-long-enough",
            algorithm="HS256",
        )

        with self.assertRaisesRegex(ValueError, "Invalid or expired access token"):
            decode_access_token(token)

    def test_rejects_malformed_token(self) -> None:
        with self.assertRaisesRegex(ValueError, "Invalid or expired access token"):
            decode_access_token("not-a-jwt")

    def test_rejects_token_with_missing_subject(self) -> None:
        now = datetime.now(timezone.utc)
        token = jwt.encode(
            {"iat": now, "exp": now + timedelta(minutes=5)},
            _TEST_SECRET.get_secret_value(),
            algorithm="HS256",
        )

        with self.assertRaisesRegex(ValueError, "Invalid or expired access token"):
            decode_access_token(token)


if __name__ == "__main__":
    unittest.main()
