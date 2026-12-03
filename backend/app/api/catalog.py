"""Read-only catalog: provider info, products and demo scenarios.

Products carry the approved wording; nothing here changes state.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import get_service
from app.core.policy_kb import (
    NEED_TYPES,
    load_products,
    load_scenarios,
    need_type,
)
from app.errors import NotFoundError
from app.services.session_service import SessionService

router = APIRouter(prefix="/api", tags=["catalog"])


@router.get("/meta")
def meta(svc: SessionService = Depends(get_service)) -> dict[str, Any]:
    """Returns the active AI provider, its models and assistant mode."""
    p = svc.provider
    return {
        "provider": p.name,
        "models": p.models,
        "assistant_mode": p.assistant.output_mode,
        "note": p.note,
    }


@router.get("/products")
def products() -> list[dict[str, Any]]:
    """Lists every approved product for the policy picker."""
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
            "checklist": [
                {"clause_id": c.clause_id, "label": c.short_label}
                for c in p.checklist
            ],
            "proposal_fields": [f.model_dump() for f in p.proposal_fields],
        }
        for p in load_products().values()
    ]


@router.get("/need-types")
def need_types() -> dict[str, str]:
    """Returns the fixed need-type vocabulary (key -> label)."""
    return NEED_TYPES


@router.get("/products/{product_id}")
def product(product_id: str) -> dict[str, Any]:
    """Returns one product with its full approved wording.

    Raises:
        NotFoundError: Unknown product (404).
    """
    p = load_products().get(product_id)
    if not p:
        raise NotFoundError(product_id, "Unknown product")
    return p.model_dump()


@router.get("/scenarios")
def scenarios() -> list[dict[str, Any]]:
    """Lists demo presets without their mock-only hints."""
    # Hide mock hints from the client; they are a backend testing aid only.
    out = []
    for s in load_scenarios().values():
        s = dict(s)
        s["script"] = [
            {k: v for k, v in ln.items() if k != "mock"}
            for ln in s.get("script", [])
        ]
        out.append(s)
    return out
