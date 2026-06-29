from __future__ import annotations

from typing import Any

from src.config import load_yaml_config
from src.schema import extract_domain


OVERRIDE_FIELDS = {
    "license_status",
    "license_type",
    "license_url",
    "copyright_notice",
    "paywall_status",
    "is_accessible_for_free",
    "tdm_reservation",
    "opt_out_status",
    "partner_status",
    "partner_provider",
}


def load_source_policies() -> dict[str, Any]:
    return load_yaml_config("source_policies.yaml", default={})


def domain_policy(domain: str, policies: dict[str, Any] | None = None) -> dict[str, Any]:
    policies = policies if policies is not None else load_source_policies()
    domains = policies.get("domains", {}) or {}
    if domain in domains:
        return domains[domain] or {}
    parts = domain.split(".")
    for idx in range(1, max(len(parts) - 1, 1)):
        candidate = ".".join(parts[idx:])
        if candidate in domains:
            policy = dict(domains[candidate] or {})
            policy.setdefault("matched_domain", candidate)
            return policy
    return {}


def source_policy_for_url(url: str, policies: dict[str, Any] | None = None) -> dict[str, Any]:
    domain = extract_domain(url)
    policy = dict(domain_policy(domain, policies=policies))
    if policy:
        policy.setdefault("domain", domain)
        policy.setdefault("matched_domain", policy.get("matched_domain") or domain)
    return policy


def policy_values(policy: dict[str, Any]) -> dict[str, Any]:
    values = dict(policy.get("policy") or {})
    for field in OVERRIDE_FIELDS:
        if field in policy:
            values[field] = policy[field]
    return {key: value for key, value in values.items() if value is not None}


def policy_evidence(policy: dict[str, Any]) -> dict[str, Any]:
    if not policy:
        return {}
    return {
        "type": "manual_policy_registry",
        "domain": policy.get("domain"),
        "matched_domain": policy.get("matched_domain"),
        "source": policy.get("source") or policy.get("evidence_url"),
        "reviewed_at": policy.get("reviewed_at"),
        "reviewer": policy.get("reviewer"),
        "confidence": policy.get("confidence", "manual_review"),
        "notes": policy.get("notes"),
        "values": policy_values(policy),
    }


def apply_source_policy_overrides(
    license_data: dict,
    paywall_data: dict,
    opt_out_data: dict,
    partner_data: dict,
    policy: dict[str, Any],
) -> tuple[dict, dict, dict, dict, dict]:
    values = policy_values(policy)
    evidence = policy_evidence(policy)
    if not values:
        return license_data, paywall_data, opt_out_data, partner_data, evidence

    license_data = dict(license_data)
    paywall_data = dict(paywall_data)
    opt_out_data = dict(opt_out_data)
    partner_data = dict(partner_data)

    for field in ("license_status", "license_type", "license_url", "copyright_notice"):
        if field in values:
            license_data[field] = values[field]
    if evidence:
        license_data.setdefault("license_evidence", {})["manual_policy"] = evidence

    for field in ("paywall_status", "is_accessible_for_free"):
        if field in values:
            paywall_data[field] = values[field]
    if evidence:
        paywall_data.setdefault("paywall_evidence", {})["manual_policy"] = evidence

    if "tdm_reservation" in values:
        opt_out_data["tdm_reservation"] = values["tdm_reservation"]
        if values["tdm_reservation"] in {"robots_ai_block", "noai_marker", "reserved"}:
            opt_out_data["opt_out_status"] = "opt_out_signal"
        elif values["tdm_reservation"] == "no_signal":
            opt_out_data["opt_out_status"] = "no_signal"
    if "opt_out_status" in values:
        opt_out_data["opt_out_status"] = values["opt_out_status"]
    if evidence:
        opt_out_data.setdefault("opt_out_evidence", []).append(evidence)

    for field in ("partner_status", "partner_provider"):
        if field in values:
            partner_data[field] = values[field]
    if evidence:
        partner_data.setdefault("partner_evidence", []).append(evidence)

    return license_data, paywall_data, opt_out_data, partner_data, evidence
