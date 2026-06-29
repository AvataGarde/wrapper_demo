from __future__ import annotations

from src.domains import extract_domain, get_metadata, is_internal_source


def classify_source(url: str) -> dict:
    domain = extract_domain(url)
    metadata = get_metadata(url)
    if is_internal_source(url):
        return {
            "domain": domain,
            "publisher": None,
            "category": "internal",
            "country": None,
            "outlet_type": None,
            "local_regional_national": None,
            "ideology_marker": None,
            "category_confidence": metadata.get("confidence", "internal_source"),
            "manual_review_required": False,
        }

    category = metadata.get("category", "other")
    confidence = metadata.get("confidence", "provisional")
    return {
        "domain": domain,
        "publisher": metadata.get("publisher"),
        "category": category,
        "country": metadata.get("country"),
        "outlet_type": metadata.get("outlet_type"),
        "local_regional_national": metadata.get("outlet_type"),
        "ideology_marker": None,
        "category_confidence": confidence,
        "manual_review_required": category == "other" and confidence != "reviewed_other",
    }
