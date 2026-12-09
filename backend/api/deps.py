"""Dépendances FastAPI : authentification et accès au service."""
from __future__ import annotations

from typing import Optional

from fastapi import Depends, Header, HTTPException, Request

from backend.core.security import AuthError, clean_identifier, dev_user_id, verify_bot_key, verify_supabase_jwt


def get_service(request: Request):
    return request.app.state.service


def get_settings(request: Request):
    return request.app.state.settings


def get_user_id(
    request: Request,
    authorization: Optional[str] = Header(None),
    x_dev_user: Optional[str] = Header(None),
    x_bot_key: Optional[str] = Header(None),
    x_discord_id: Optional[str] = Header(None),
) -> str:
    settings, service = request.app.state.settings, request.app.state.service
    try:
        if x_bot_key is not None:                                   # canal bot Discord
            if not verify_bot_key(x_bot_key, settings.bot_api_key):
                raise AuthError("Clé bot invalide.")
            return service.repo.resolve_discord_user(clean_identifier(x_discord_id, "X-Discord-Id"))
        if settings.auth_mode == "dev":                             # développement local uniquement
            if not x_dev_user:
                raise AuthError("En-tête X-Dev-User requis (mode dev).")
            return dev_user_id(x_dev_user)
        if not authorization or not authorization.lower().startswith("bearer "):
            raise AuthError("Authentification requise.")
        return verify_supabase_jwt(authorization[7:].strip(), settings.supabase_jwt_secret,
                                   settings.supabase_jwks_url)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc), headers={"WWW-Authenticate": "Bearer"})


def require_admin(user_id: str = Depends(get_user_id), settings=Depends(get_settings)) -> str:
    if settings.auth_mode != "dev" and user_id not in settings.admin_user_ids:
        raise HTTPException(status_code=403, detail="Réservé aux administrateurs.")
    return user_id
