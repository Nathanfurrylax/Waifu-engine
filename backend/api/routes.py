"""Endpoints de l'API (voir README pour la liste)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from recommendation_engine.models import Trait

from ..schemas.schemas import CharacterCreate, FeedbackIn, RatingIn, WeightsIn
from ..integrations.waifu_best import WaifuBestClient
from ..integrations.nekosapi import NekosAPIClient
from .deps import get_service, get_user_id, require_admin, get_settings
from .serializers import char_out, rec_out

router = APIRouter()


@router.get("/health")
def health():
    return {"status": "ok"}


# ---------------------------------------------------------------- catalogue
@router.get("/characters")
def list_characters(q: str | None = Query(None, max_length=100), limit: int = Query(50, ge=1, le=200),
                    offset: int = Query(0, ge=0), service=Depends(get_service), _: str = Depends(get_user_id)):
    return [char_out(c, traits=False) for c in service.search_characters(q, limit, offset)]


@router.get("/catalog/sources")
def catalog_sources(_: str = Depends(get_user_id), settings=Depends(get_settings)):
    return {"sources": [
        {"id": "jikan", "name": "Jikan", "type": "character_catalog", "status": "enabled"},
        {"id": "anilist", "name": "AniList", "type": "character_catalog", "status": "enabled"},
        {"id": "canelacho", "name": "Canelacho", "type": "character_catalog", "status": "enabled"},
        {"id": "waifu_best", "name": "Waifu.best", "type": "sfw_images", "status": "enabled"},
        {"id": "nekosapi", "name": "NekosAPI", "type": "sfw_images", "status": "enabled"},
        {"id": "mywaifulist", "name": "MyWaifuList", "type": "character_catalog",
         "status": "requires_developer_api_key_and_safe_endpoint_review"}
    ]}


@router.post("/catalog/import/{provider}")
def import_catalog(provider: str, q: str = Query(..., min_length=1, max_length=100),
                   limit: int = Query(20, ge=1, le=25), service=Depends(get_service),
                   _: str = Depends(require_admin)):
    try:
        return service.import_catalog_characters(provider, q, limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/catalog/images/{provider}")
def catalog_images(provider: str, tags: str | None = Query(None, max_length=200),
                   limit: int = Query(10, ge=1, le=50), offset: int = Query(0, ge=0),
                   _: str = Depends(get_user_id)):
    tag_list = [x.strip() for x in (tags or "").split(",") if x.strip()]
    try:
        if provider == "nekosapi":
            return NekosAPIClient().search_images(tag_list, limit, offset)
        if provider == "waifu_best":
            # L'endpoint public documenté est utilisé sans paramètre de contenu adulte.
            return WaifuBestClient().images(tag_list)
        raise HTTPException(status_code=404, detail="Fournisseur d'images inconnu.")
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

