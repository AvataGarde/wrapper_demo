from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import yaml


POLICY_FIELDS = [
    "license_status",
    "license_type",
    "license_url",
    "paywall_status",
    "is_accessible_for_free",
    "tdm_reservation",
    "opt_out_status",
    "partner_status",
    "partner_provider",
]

META_FIELDS = [
    "reviewed_at",
    "reviewer",
    "evidence_url",
    "confidence",
    "notes",
]


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _parse_bool(value: str) -> bool | None:
    lowered = value.strip().lower()
    if lowered in {"true", "yes", "1", "y"}:
        return True
    if lowered in {"false", "no", "0", "n"}:
        return False
    return None


def row_to_policy_entry(row: dict[str, Any]) -> tuple[str, dict] | None:
    domain = _clean(row.get("domain")).lower()
    if not domain:
        return None

    policy: dict[str, Any] = {}
    for field in POLICY_FIELDS:
        value = _clean(row.get(field))
        if not value:
            continue
        if field == "is_accessible_for_free":
            parsed = _parse_bool(value)
            if parsed is None:
                raise ValueError(f"Invalid boolean for {domain}.{field}: {value!r}")
            policy[field] = parsed
        else:
            policy[field] = value

    if not policy:
        return None

    evidence_url = _clean(row.get("evidence_url"))
    if not evidence_url:
        raise ValueError(f"Policy row for {domain} has policy values but no evidence_url")

    entry: dict[str, Any] = {
        "source": evidence_url,
        "policy": policy,
    }
    for field in META_FIELDS:
        value = _clean(row.get(field))
        if value:
            key = "source" if field == "evidence_url" else field
            entry[key] = value
    return domain, entry


def read_policy_template_csv(path: Path) -> list[tuple[str, dict]]:
    entries: list[tuple[str, dict]] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            entry = row_to_policy_entry(row)
            if entry is not None:
                entries.append(entry)
    return entries


def load_existing_policy(path: Path) -> dict:
    if not path.exists():
        return {"domains": {}}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    data.setdefault("domains", {})
    return data


def merge_policy_entries(existing: dict, entries: list[tuple[str, dict]]) -> dict:
    merged = dict(existing)
    domains = dict(merged.get("domains") or {})
    for domain, entry in entries:
        previous = dict(domains.get(domain) or {})
        previous.update({key: value for key, value in entry.items() if key != "policy"})
        previous_policy = dict(previous.get("policy") or {})
        previous_policy.update(entry.get("policy") or {})
        previous["policy"] = previous_policy
        domains[domain] = previous
    merged["domains"] = domains
    return merged


def write_policy_yaml(policy: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(policy, sort_keys=True, allow_unicode=False),
        encoding="utf-8",
    )
