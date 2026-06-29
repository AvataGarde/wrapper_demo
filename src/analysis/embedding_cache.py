from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Iterable


def embedding_text_hash(text: str) -> str:
    normalized = re.sub(r"\s+", " ", (text or "").replace("\x00", " ")).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def vector_to_pgvector(vector: list[float]) -> str:
    return "[" + ",".join(f"{float(value):.8f}" for value in vector) + "]"


def parse_pgvector(value: Any) -> list[float]:
    if value is None:
        return []
    if isinstance(value, list):
        return [float(item) for item in value]
    text = str(value).strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    if not text:
        return []
    return [float(part.strip()) for part in text.split(",") if part.strip()]


def load_text_embedding_cache(
    conn,
    *,
    model: str,
    texts: Iterable[str],
) -> dict[str, list[float]]:
    text_by_hash = {
        embedding_text_hash(text): text
        for text in texts
        if text
    }
    if not text_by_hash:
        return {}
    rows: dict[str, list[float]] = {}
    hashes = list(text_by_hash)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT text_hash, embedding
            FROM embedding_cache
            WHERE model = %s
              AND text_hash = ANY(%s)
            """,
            (model, hashes),
        )
        for text_hash, embedding in cur.fetchall():
            text = text_by_hash.get(text_hash)
            if text:
                vector = parse_pgvector(embedding)
                if vector:
                    rows[text] = vector
    return rows


def upsert_text_embedding_cache(
    conn,
    *,
    model: str,
    embeddings: dict[str, list[float]],
    entity_type: str = "faithful_diversity_text",
) -> int:
    written = 0
    with conn.cursor() as cur:
        for text, vector in embeddings.items():
            if not text or not vector:
                continue
            metadata = {"text_preview": text[:240]}
            cur.execute(
                """
                INSERT INTO embedding_cache (
                    model, text_hash, text_chars, entity_type, embedding, metadata_json
                )
                VALUES (%s, %s, %s, %s, %s::vector, %s::jsonb)
                ON CONFLICT (model, text_hash) DO UPDATE
                SET text_chars = EXCLUDED.text_chars,
                    entity_type = COALESCE(embedding_cache.entity_type, EXCLUDED.entity_type),
                    embedding = EXCLUDED.embedding,
                    metadata_json = EXCLUDED.metadata_json,
                    updated_at = NOW()
                """,
                (
                    model,
                    embedding_text_hash(text),
                    len(text),
                    entity_type,
                    vector_to_pgvector(vector),
                    json.dumps(metadata, ensure_ascii=False),
                ),
            )
            written += 1
    return written
