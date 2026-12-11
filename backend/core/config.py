"""Configuration lue depuis l'environnement (voir .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass
class Settings:
    env: str = "development"
    auth_mode: str = "dev"
    supabase_url: str = ""
    supabase_anon_key: str = ""             # clé publique anon/publishable, exposable au navigateur
    supabase_service_key: str = ""          # clé secrète : serveur uniquement
    supabase_jwt_secret: str = ""
    supabase_jwks_url: str = ""
    bot_api_key: str = ""
    admin_user_ids: set = field(default_factory=set)
    cors_origins: list = field(default_factory=lambda: ["http://localhost:8080", "http://127.0.0.1:8080"])
    embedder: str = "hashing"

    @classmethod
    def from_env(cls) -> "Settings":
        e = os.environ.get
        return cls(
            env=e("APP_ENV", "development"),
            auth_mode=e("AUTH_MODE", "dev"),
            supabase_url=e("SUPABASE_URL", ""),
            supabase_anon_key=e("SUPABASE_ANON_KEY", e("SUPABASE_PUBLISHABLE_KEY", "")),
            supabase_service_key=e("SUPABASE_SERVICE_KEY", ""),
            supabase_jwt_secret=e("SUPABASE_JWT_SECRET", ""),
            supabase_jwks_url=e("SUPABASE_JWKS_URL", ""),
            bot_api_key=e("BOT_API_KEY", ""),
            admin_user_ids={x.strip() for x in e("ADMIN_USER_IDS", "").split(",") if x.strip()},
            cors_origins=[x.strip() for x in e("CORS_ORIGINS", "http://localhost:8080,http://127.0.0.1:8080").split(",") if x.strip()],
            embedder=e("EMBEDDER", "hashing"),
        )

    def validate(self) -> None:
        """Refuse les configurations dangereuses au démarrage."""
        if self.env == "production":
            if self.auth_mode == "dev":
                raise RuntimeError("AUTH_MODE=dev est interdit en production.")
            if "*" in self.cors_origins:
                raise RuntimeError("CORS_ORIGINS ne doit pas contenir '*' en production.")
            if self.auth_mode == "supabase" and (not self.supabase_url or not self.supabase_anon_key):
                raise RuntimeError("SUPABASE_URL et SUPABASE_ANON_KEY sont requis pour le frontend.")
        if self.auth_mode == "supabase" and not (self.supabase_jwt_secret or self.supabase_jwks_url):
            raise RuntimeError("AUTH_MODE=supabase exige SUPABASE_JWT_SECRET ou SUPABASE_JWKS_URL.")
