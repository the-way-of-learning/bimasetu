"""Read-only catalog: provider info, products (approved wording), demo scenarios."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_service
from app.core.policy_kb import NEED_TYPES, load_products, load_scenarios, need_type
from app.services.session_service import SessionService

router = APIRouter(prefix="/api", tags=["catalog"])


@router.get("/meta")
def meta(svc: SessionService = Depends(get_service)) -> dict[str, Any]:
    p = svc.provider
    return {"provider": p.name, "models": p.models, "assistant_mode": p.assistant.output_mode, "note": p.note}


@router.get("/products")
def products() -> list[dict[str, Any]]:
    return [
        {
            "product_id": p.product_id,
            "product_name": p.product_name,
            "version": p.version,
            "headline": p.headline,
            "insurer_name": p.insurer_name,
            "category": p.category,
            "product_type": p.product_type,
            "need_type": need_type(p),
            "overview": p.overview.get("en", []),
            "points": len(p.checklist),
            "checklist": [{"clause_id": c.clause_id, "label": c.short_label} for c in p.checklist],
            "proposal_fields": [f.model_dump() for f in p.proposal_fields],
        }
        for p in load_products().values()
    ]


@router.get("/need-types")
def need_types() -> dict[str, str]:
    """Fixed vocabulary for "what is the customer looking for?" (key -> label)."""
    return NEED_TYPES


@router.get("/products/{product_id}")
def product(product_id: str) -> dict[str, Any]:
    p = load_products().get(product_id)
    if not p:
        raise HTTPException(404, "Unknown product")
    return p.model_dump()


@router.get("/scenarios")
def scenarios() -> list[dict[str, Any]]:
    # Hide mock hints from the client; they are a backend testing aid only.
    out = []
    for s in load_scenarios().values():
        s = dict(s)
        s["script"] = [{k: v for k, v in ln.items() if k != "mock"} for ln in s.get("script", [])]
        out.append(s)
    return out
