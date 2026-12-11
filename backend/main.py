"""Point d'entrée FastAPI : uvicorn backend.main:app --reload."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from recommendation_engine import RecommendationEngine
from recommendation_engine.embeddings import get_embedder

from .api.routes import router
from .core.config import Settings
from .services.errors import NotFoundError, ValidationError
from .services.recommendation_service import RecommendationService
from .services.repository import InMemoryRepository


def build_repository(settings: Settings):
    if settings.supabase_url and settings.supabase_service_key:
        from .services.supabase_repository import SupabaseRepository
        return SupabaseRepository(settings.supabase_url, settings.supabase_service_key)
    if settings.env == "production":
        raise RuntimeError("SUPABASE_URL et SUPABASE_SERVICE_KEY sont requis en production.")
    from database.seed_data import sample_characters
    return InMemoryRepository(sample_characters())


def create_app(settings: Settings | None = None, repo=None) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.validate()
    prod = settings.env == "production"
    app = FastAPI(title="Waifu Recommendation Engine", version=RecommendationEngine.VERSION,
                  docs_url=None if prod else "/docs", redoc_url=None,
                  openapi_url=None if prod else "/openapi.json")
    app.state.settings = settings
    app.state.service = RecommendationService(repo or build_repository(settings),
                                              RecommendationEngine(), get_embedder(settings.embedder))
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
                       allow_methods=["GET", "POST", "PUT", "DELETE"],
                       allow_headers=["Authorization", "Content-Type", "X-Dev-User"])

    @app.exception_handler(NotFoundError)
    async def _nf(_: Request, exc: NotFoundError):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(ValidationError)
    async def _val(_: Request, exc: ValidationError):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.get("/public-config")
    def public_config():
        # Seules les valeurs publiques Supabase sont envoyées au navigateur.
        return {"supabase_url": settings.supabase_url,
                "supabase_anon_key": settings.supabase_anon_key,
                "auth_mode": settings.auth_mode}

    app.include_router(router)

    # Vercel détecte FastAPI et publie ces fichiers statiques sur son CDN.
    frontend_dir = Path(__file__).resolve().parents[1] / "frontend"
    if frontend_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
    return app


app = create_app() if __name__ != "__main__" else None
