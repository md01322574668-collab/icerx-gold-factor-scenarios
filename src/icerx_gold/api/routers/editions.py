"""Immutable, content-addressed edition endpoints."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict

from icerx_gold.scenarios import ScenarioRequest, simulate
from icerx_gold.scenarios.editions import EditionDiff, EditionMeta, StoredEdition

from ..deps import Editions

router = APIRouter(prefix="/api/v2", tags=["GoldMind editions"])


class FreezeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario: ScenarioRequest


@router.get("/editions", response_model=list[EditionMeta])
def list_editions(editions: Editions, limit: Annotated[int, Query(ge=1, le=100)] = 20):
    return editions.list(limit=limit)


@router.post("/editions/freeze", response_model=EditionMeta)
@router.post("/editions", response_model=EditionMeta)
def freeze(body: FreezeRequest, editions: Editions):
    return editions.freeze(simulate(body.scenario))


@router.get("/editions/compare", response_model=EditionDiff)
def compare(
    editions: Editions,
    a: Annotated[str, Query(min_length=1, max_length=128)],
    b: Annotated[str, Query(min_length=1, max_length=128)],
):
    try:
        return editions.compare(a, b)
    except KeyError as exc:
        raise HTTPException(404, "One or more editions do not exist.") from exc
    except ValueError as exc:
        raise HTTPException(422, "Invalid edition identifiers or unverifiable content.") from exc


@router.get("/editions/{edition_id}", response_model=StoredEdition)
def get_edition(edition_id: str, editions: Editions):
    if len(edition_id) > 128:
        raise HTTPException(422, "Invalid edition identifier.")
    try:
        value = editions.get(edition_id)
    except ValueError as exc:
        raise HTTPException(422, "Invalid edition identifier or unverifiable content.") from exc
    if value is None:
        raise HTTPException(404, "Edition does not exist.")
    return value
