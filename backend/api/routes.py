"""Endpoints de l'API (voir README pour la liste)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from recommendation_engine.models import Trait

from ..schemas.schemas import CharacterCreate, FeedbackIn, RatingIn, WeightsIn
from ..integrations.waifu_best import WaifuBestClient
from ..integrations.nekosapi import NekosAPIClient
from .deps import get_service, get_user_id, get_settings, require_admin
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
def catalog_sources(user: str = Depends(get_user_id), settings=Depends(get_settings)):
    return {"can_import": settings.auth_mode == "dev" or user in settings.admin_user_ids, "sources": [
        {"id": "jikan", "name": "Jikan", "type": "character_catalog", "status": "enabled"},
        {"id": "anilist", "name": "AniList", "type": "character_catalog", "status": "enabled"},
        {"id": "canelacho", "name": "Canelacho", "type": "character_catalog", "status": "enabled"},
        {"id": "waifu_best", "name": "Waifu.best", "type": "sfw_images", "status": "enabled"},
        {"id": "nekosapi", "name": "NekosAPI", "type": "sfw_images", "status": "enabled"},
        {"id": "mywaifulist", "name": "MyWaifuList", "type": "character_catalog",
         "status": "requires_developer_api_key_and_safe_endpoint_review"}
    ]}


@router.get("/catalog/search/{provider}")
def search_external_catalog(provider: str, q: str = Query(..., min_length=1, max_length=100),
                            limit: int = Query(20, ge=1, le=25), service=Depends(get_service),
                            _: str = Depends(get_user_id)):
    try:
        return service.search_external_characters(provider, q, limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/catalog/import/{provider}/{external_id}")
def import_selected_character(provider: str, external_id: str, q: str = Query(..., min_length=1, max_length=100),
                              service=Depends(get_service), _: str = Depends(require_admin)):
    try:
        return service.import_external_character(provider, q, external_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/catalog/verify/{character_id}")
def verify_catalog_import(character_id: str, service=Depends(get_service), _: str = Depends(get_user_id)):
    try:
        return service.verify_catalog_character(character_id)
    except Exception as exc:
        from backend.services.errors import NotFoundError
        if isinstance(exc, NotFoundError):
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        raise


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



@router.get("/characters/{character_id}")
def get_character(character_id: str, service=Depends(get_service), user: str = Depends(get_user_id)):
    out = char_out(service.get_character(character_id))
    st = service.my_state(user, character_id)
    out["my_state"] = None if st is None else {"favorite": st.favorite, "rating": st.rating,
                                               "feedback": st.feedback, "not_interested": st.not_interested}
    return out


@router.post("/characters", status_code=201)
def create_character(body: CharacterCreate, service=Depends(get_service), _: str = Depends(require_admin)):
    traits = [Trait(t.category, t.value, t.intensity, t.confidence, "manual") for t in body.traits]
    return char_out(service.create_character(body.name, body.description, traits, body.image_url))


# ------------------------------------------------------------------- favoris
@router.get("/favorites")
def list_favorites(service=Depends(get_service), user: str = Depends(get_user_id)):
    return [char_out(c, traits=False) for c in service.list_favorites(user)]


@router.post("/favorites/{character_id}")
def add_favorite(character_id: str, service=Depends(get_service), user: str = Depends(get_user_id)):
    service.add_favorite(user, character_id)
    return {"ok": True}


@router.delete("/favorites/{character_id}")
def remove_favorite(character_id: str, service=Depends(get_service), user: str = Depends(get_user_id)):
    service.remove_favorite(user, character_id)
    return {"ok": True}


# -------------------------------------------------------- notes et appréciations
@router.post("/ratings/{character_id}")
@router.put("/ratings/{character_id}")
def rate(character_id: str, body: RatingIn, service=Depends(get_service), user: str = Depends(get_user_id)):
    service.rate(user, character_id, body.score)
    return {"ok": True}


@router.post("/feedback/{character_id}")
def feedback(character_id: str, body: FeedbackIn, service=Depends(get_service), user: str = Depends(get_user_id)):
    service.feedback(user, character_id, body.value)
    return {"ok": True}


# ----------------------------------------------------------- recommandations
def _payload(service, result: dict) -> dict:
    items = []
    for r in result["items"]:
        items.append(rec_out(r, service.get_character(r.character_id)))
    return {"items": items, "meta": result["meta"]}


@router.get("/recommendations")
def recommendations(limit: int = Query(20, ge=1, le=50), refresh: bool = False,
                    service=Depends(get_service), user: str = Depends(get_user_id)):
    return _payload(service, service.recommendations(user, limit, refresh))


@router.post("/recommendations/refresh")
def refresh(limit: int = Query(20, ge=1, le=50), service=Depends(get_service), user: str = Depends(get_user_id)):
    return _payload(service, service.recommendations(user, limit, True))


@router.get("/recommendations/history")
def history(limit: int = Query(100, ge=1, le=500), service=Depends(get_service), user: str = Depends(get_user_id)):
    return [{"created_at": created.isoformat(), **rec_out(r, service.get_character(r.character_id))}
            for created, r in service.history(user, limit)]


@router.get("/recommendations/{rec_id}/explanation")
def explanation(rec_id: str, service=Depends(get_service), user: str = Depends(get_user_id)):
    data = service.explanation(user, rec_id)
    rec = data["recommendation"]
    return {**rec_out(rec, data["character"]), "parts": rec.parts}


# ------------------------------------------------------------------ préférences
@router.get("/preferences/profile")
def profile(service=Depends(get_service), user: str = Depends(get_user_id)):
    return service.profile(user)


@router.put("/preferences/weights")
def weights(body: WeightsIn, service=Depends(get_service), user: str = Depends(get_user_id)):
    return service.update_weights(user, body.weights)
