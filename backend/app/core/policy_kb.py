"""Policy knowledge base: loads approved wordings from `data/policies/*.md`.

Why Markdown: compliance teams can read, review and version these files in
Git, and the same text is handed to the model as grounding. Format (see the
files for full examples):

    ---                          <- YAML frontmatter: product metadata
    product_id: demo_term_plan_v2_1
    ...
    ---
    ## [CL-4.2] No Maturity Payout   <- one clause per `## [ID] Title`
    - **Mandatory Checklist Item:** Yes (`point_id: no_maturity_payout`)
    - **Short Label:** No maturity payout
    - **Rule:** ...
    - **Wrong-Promise Trigger:** ...
    - **Form Fields:** tobacco_use, pre_existing_conditions
    - **Customer Summary (hi):** ...

This module is deterministic and has no AI dependency. Clause IDs parsed here
are the ONLY clause IDs the guard will accept from a model.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.config import DATA_DIR
from app.domain.models import Clause, Product, ProposalField
from app.errors import NotFoundError, PolicyParseError

__all__ = [
    "NEED_TYPES",
    "PolicyParseError",
    "clean_need_types",
    "get_product",
    "load_products",
    "load_scenarios",
    "need_type",
    "parse_policy_markdown",
    "policy_as_grounding_text",
]

_FRONTMATTER = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.S)
_CLAUSE_HEADING = re.compile(
    r"^##\s*\[(?P<id>[A-Z]+-[\d.]+)\]\s*(?P<title>.+?)\s*$", re.M
)
_FIELD = re.compile(r"^-\s*\*\*(?P<key>[^*]+?):\*\*\s*(?P<value>.+?)\s*$", re.M)
_POINT_ID = re.compile(r"point_id:\s*([a-z0-9_]+)")
_SUMMARY_KEY = re.compile(r"customer summary \((?P<lang>[a-z]{2})\)")


def parse_policy_markdown(text: str, source: str = "<string>") -> Product:
    """Parses one policy file into a `Product`.

    Args:
        text: The Markdown file content.
        source: File name used in error messages.

    Returns:
        The product with every clause, in file order.

    Raises:
        PolicyParseError: The file is malformed (missing frontmatter, missing
            fields, no clauses, duplicate clause IDs, or a mandatory clause
            without a point_id).
    """
    m = _FRONTMATTER.match(text.lstrip("﻿"))
    if not m:
        raise PolicyParseError(f"{source}: missing YAML frontmatter")
    meta: dict[str, Any] = yaml.safe_load(m.group(1)) or {}
    body = m.group(2)

    for required in ("product_id", "product_name", "version", "product_type"):
        if required not in meta:
            raise PolicyParseError(
                f"{source}: frontmatter missing '{required}'"
            )

    headings = list(_CLAUSE_HEADING.finditer(body))
    clauses: list[Clause] = []
    for i, h in enumerate(headings):
        block = body[
            h.end() : headings[i + 1].start()
            if i + 1 < len(headings)
            else len(body)
        ]
        fields = {
            f.group("key").strip().lower(): f.group("value").strip()
            for f in _FIELD.finditer(block)
        }

        mandatory_raw = fields.get("mandatory checklist item", "No")
        mandatory = mandatory_raw.lower().startswith("yes")
        pid = _POINT_ID.search(mandatory_raw)
        if mandatory and not pid:
            raise PolicyParseError(
                f"{source}: [{h.group('id')}] is mandatory but has no point_id"
            )

        summaries = {}
        for key, value in fields.items():
            sm = _SUMMARY_KEY.fullmatch(key)
            if sm:
                summaries[sm.group("lang")] = value

        clauses.append(
            Clause(
                clause_id=h.group("id"),
                title=h.group("title"),
                point_id=pid.group(1) if pid else None,
                mandatory=mandatory,
                short_label=fields.get("short label", h.group("title")),
                rule=fields.get("rule", ""),
                misstatement=fields.get("wrong-promise trigger")
                or fields.get("common misstatement"),
                form_check=fields.get("form mismatch check"),
                form_fields=[
                    f.strip()
                    for f in fields.get("form fields", "").split(",")
                    if f.strip()
                ],
                summaries=summaries,
            )
        )

    if not clauses:
        raise PolicyParseError(f"{source}: no [CLAUSE-ID] sections found")
    ids = [c.clause_id for c in clauses]
    if len(ids) != len(set(ids)):
        raise PolicyParseError(f"{source}: duplicate clause IDs")

    return Product(
        product_id=meta["product_id"],
        product_name=meta["product_name"],
        version=str(meta["version"]),
        product_type=meta["product_type"],
        insurer_name=meta.get("insurer_name", "Demo Insurance"),
        headline=meta.get("headline", ""),
        category=meta.get("category", meta["product_type"]),
        proposal_fields=[
            ProposalField(**f) for f in meta.get("proposal_form_fields", [])
        ],
        overview={
            k: list(v) for k, v in (meta.get("customer_overview") or {}).items()
        },
        meta=meta,
        clauses=clauses,
    )


@lru_cache
def load_products(
    policies_dir: Path = DATA_DIR / "policies",
) -> dict[str, Product]:
    """Loads every policy file once (cached for the process lifetime).

    Args:
        policies_dir: Folder holding the `*.md` policy files.

    Returns:
        Products keyed by product_id.

    Raises:
        PolicyParseError: Any policy file is malformed.
    """
    products: dict[str, Product] = {}
    for path in sorted(policies_dir.glob("*.md")):
        p = parse_policy_markdown(
            path.read_text(encoding="utf-8"), source=path.name
        )
        products[p.product_id] = p
    return products


def get_product(product_id: str) -> Product:
    """Returns one approved product.

    Raises:
        NotFoundError: No policy file declares this product_id. Also a
            KeyError, for older callers.
    """
    try:
        return load_products()[product_id]
    except KeyError as e:
        raise NotFoundError(f"product {product_id}") from e


@lru_cache
def load_scenarios() -> dict[str, dict[str, Any]]:
    """Loads the demo presets from data/scenarios.json.

    Returns:
        Scenarios (customer, proposal form, scripted lines) keyed by ID.
    """
    raw = json.loads((DATA_DIR / "scenarios.json").read_text(encoding="utf-8"))
    return {s["scenario_id"]: s for s in raw["scenarios"]}


def policy_as_grounding_text(product: Product) -> str:
    """Renders the approved wording compactly for use inside prompts.

    Args:
        product: The product to render.

    Returns:
        One line per clause with its rule, misstatement and form checks.
    """
    lines = [
        f"PRODUCT: {product.product_name} "
        f"(version {product.version}, {product.product_type})"
    ]
    for c in product.clauses:
        tag = (
            f"MUST-EXPLAIN point_id={c.point_id}"
            if c.mandatory
            else "reference"
        )
        lines.append(f"[{c.clause_id}] {c.title} ({tag})")
        lines.append(f"  Rule: {c.rule}")
        if c.misstatement:
            lines.append(f"  Wrong / misleading if said: {c.misstatement}")
        if c.form_check:
            fields = ", ".join(c.form_fields)
            lines.append(f"  Form check: {c.form_check} Fields: {fields}")
    return "\n".join(lines)


# ------------------------------------------------------------------------------
# Insurance need types — the fixed vocabulary for "what is the customer looking
# for?"
# ------------------------------------------------------------------------------
# The needs conversation is summarised into these keys (by the model, validated
# here), and each product maps to one of them. Comparing the two is a plain set
# lookup, so "the chosen policy matches what the customer asked for" is a fact
# computed in code, never an AI recommendation.
NEED_TYPES: dict[str, str] = {
    "health": "Health insurance",
    "term_life": "Term life insurance",
    "savings": "Savings / investment plan",
    "child": "Child plan",
    "retirement": "Retirement / pension",
    "motor": "Motor insurance",
    "other": "Other",
}


def need_type(product: Product) -> str:
    """Returns the need type a product serves.

    Uses the frontmatter `need_type`, else infers it from `product_type`.
    """
    declared = str(product.meta.get("need_type", "")).strip()
    if declared in NEED_TYPES:
        return declared
    kind = product.product_type.lower()
    for key, words in (
        ("health", ("health", "medical", "floater")),
        ("term_life", ("term",)),
        ("child", ("child",)),
        ("retirement", ("pension", "retire", "annuity")),
        ("savings", ("endowment", "savings", "ulip", "money_back")),
        ("motor", ("motor", "car", "bike")),
    ):
        if any(w in kind for w in words):
            return key
    return "other"


def clean_need_types(values: list[str]) -> list[str]:
    """Filters model-proposed need types to known keys.

    Model output is untrusted: keep only known keys, in order, without
    duplicates.
    """
    out: list[str] = []
    for v in values:
        k = str(v).strip().lower().replace(" ", "_").replace("-", "_")
        if k in NEED_TYPES and k not in out:
            out.append(k)
    return out
