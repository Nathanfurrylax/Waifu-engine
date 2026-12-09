"""Vérification des jetons et clés. Fonctions pures (sans FastAPI) pour être testables."""
from __future__ import annotations

import hmac
import re
import uuid


class AuthError(Exception):
    pass


def verify_supabase_jwt(token: str, secret: str = "", jwks_url: str = "", audience: str = "authenticated") -> str:
    """Valide un JWT Supabase et renvoie l'identifiant utilisateur (claim 'sub')."""
    import jwt  # PyJWT
    try:
        if jwks_url:
            key = jwt.PyJWKClient(jwks_url).get_signing_key_from_jwt(token).key
            algs = ["ES256", "RS256"]
        elif secret:
            key, algs = secret, ["HS256"]
        else:
            raise AuthError("Aucune clé de vérification configurée.")
        claims = jwt.decode(token, key, algorithms=algs, audience=audience,
                            options={"require": ["exp", "sub"]})
    except AuthError:
        raise
    except Exception as exc:                      # signature, expiration, audience, format...
        raise AuthError("Jeton invalide ou expiré.") from exc
    sub = str(claims.get("sub", ""))
    if not sub:
        raise AuthError("Jeton sans identifiant utilisateur.")
    return sub


def verify_bot_key(provided: str | None, expected: str) -> bool:
    """Comparaison à temps constant. Une clé attendue vide désactive l'accès bot."""
    if not expected or not provided:
        return False
    return hmac.compare_digest(provided.encode(), expected.encode())


_SAFE_ID = re.compile(r"^[A-Za-z0-9_.:\-]{1,64}$")


def clean_identifier(value: str | None, what: str = "identifiant") -> str:
    if not value or not _SAFE_ID.match(value):
        raise AuthError(f"{what} invalide.")
    return value


def dev_user_id(name: str) -> str:
    """Identifiant déterministe pour le mode développement (uuid5)."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"dev:{clean_identifier(name, 'X-Dev-User')}"))
