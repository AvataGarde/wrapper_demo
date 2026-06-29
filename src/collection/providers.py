from __future__ import annotations


def dedupe_providers(providers: list[str]) -> tuple[list[str], list[str]]:
    seen: set[str] = set()
    unique: list[str] = []
    duplicates: list[str] = []
    for provider in providers:
        if provider in seen:
            duplicates.append(provider)
            continue
        seen.add(provider)
        unique.append(provider)
    return unique, duplicates
