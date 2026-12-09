import time
import unittest

import jwt

from backend.core.config import Settings
from backend.core.security import AuthError, clean_identifier, dev_user_id, verify_bot_key, verify_supabase_jwt

SECRET = "x" * 40


def token(**over):
    claims = {"sub": "user-123", "aud": "authenticated", "exp": int(time.time()) + 600}
    claims.update(over)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, SECRET, algorithm="HS256")


class SecurityTests(unittest.TestCase):
    def test_valid_token(self):
        self.assertEqual(verify_supabase_jwt(token(), SECRET), "user-123")

    def test_expired_token_rejected(self):
        with self.assertRaises(AuthError):
            verify_supabase_jwt(token(exp=int(time.time()) - 10), SECRET)

    def test_wrong_secret_rejected(self):
        with self.assertRaises(AuthError):
            verify_supabase_jwt(token(), "y" * 40)

    def test_wrong_audience_rejected(self):
        with self.assertRaises(AuthError):
            verify_supabase_jwt(token(aud="anon"), SECRET)

    def test_missing_sub_rejected(self):
        with self.assertRaises(AuthError):
            verify_supabase_jwt(token(sub=None), SECRET)

    def test_alg_none_rejected(self):
        forged = jwt.encode({"sub": "admin", "aud": "authenticated", "exp": int(time.time()) + 600}, None, algorithm="none")
        with self.assertRaises(AuthError):
            verify_supabase_jwt(forged, SECRET)

    def test_garbage_and_no_key(self):
        with self.assertRaises(AuthError):
            verify_supabase_jwt("not-a-jwt", SECRET)
        with self.assertRaises(AuthError):
            verify_supabase_jwt(token(), "")

    def test_bot_key(self):
        self.assertTrue(verify_bot_key("secret", "secret"))
        self.assertFalse(verify_bot_key("nope", "secret"))
        self.assertFalse(verify_bot_key(None, "secret"))
        self.assertFalse(verify_bot_key("", ""))             # clé non configurée = accès bot désactivé

    def test_identifiers(self):
        self.assertEqual(clean_identifier("123456789012345678"), "123456789012345678")
        for bad in ("", "a b", "x" * 100, "../etc", "a;drop"):
            with self.assertRaises(AuthError):
                clean_identifier(bad)
        self.assertEqual(dev_user_id("alice"), dev_user_id("alice"))
        self.assertNotEqual(dev_user_id("alice"), dev_user_id("bob"))

    def test_settings_refuse_dangerous_production(self):
        with self.assertRaises(RuntimeError):
            Settings(env="production", auth_mode="dev").validate()
        with self.assertRaises(RuntimeError):
            Settings(env="production", auth_mode="supabase", supabase_jwt_secret=SECRET, cors_origins=["*"]).validate()
        with self.assertRaises(RuntimeError):
            Settings(auth_mode="supabase").validate()
        Settings(env="production", auth_mode="supabase", supabase_jwt_secret=SECRET,
                 cors_origins=["https://example.org"]).validate()


if __name__ == "__main__":
    unittest.main()
