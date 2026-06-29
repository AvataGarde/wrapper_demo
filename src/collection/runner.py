from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.collection.providers import dedupe_providers
from src.collection.retry import run_with_retry
from src.collection.validation import apply_validation
from src.config import git_commit
from src.storage import OUTPUTS_DIR, next_attempt_no, save_with_mode

BATCH_DIR = OUTPUTS_DIR / "batches"


def manifest_path(batch_name: str) -> Path:
    safe_name = batch_name.replace("/", "-").replace("\\", "-")
    return BATCH_DIR / f"{safe_name}.json"


def default_batch_name() -> str:
    return f"batch-{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H%M%SZ')}"


def load_manifest(batch_name: str) -> dict[str, Any]:
    path = manifest_path(batch_name)
    if not path.exists():
        raise FileNotFoundError(f"Batch manifest not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def write_manifest(manifest: dict[str, Any]) -> Path:
    BATCH_DIR.mkdir(parents=True, exist_ok=True)
    path = manifest_path(manifest["batch_name"])
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def create_manifest(
    batch_name: str,
    prompts: list[dict],
    providers: list[str],
    repeat: int,
    retrieval_mode: str,
) -> dict[str, Any]:
    providers, _duplicates = dedupe_providers(providers)
    counters: dict[tuple[str, str], int] = defaultdict(int)
    starts = {
        (prompt["id"], provider): next_attempt_no(prompt["id"], provider)
        for prompt in prompts
        for provider in providers
    }
    jobs: list[dict[str, Any]] = []
    for _ in range(repeat):
        for prompt in prompts:
            for provider in providers:
                key = (prompt["id"], provider)
                attempt_no = starts[key] + counters[key]
                counters[key] += 1
                jobs.append({
                    "prompt": prompt,
                    "prompt_id": prompt["id"],
                    "provider": provider,
                    "attempt_no": attempt_no,
                    "retrieval_mode": retrieval_mode,
                    "status": "pending",
                    "path": None,
                    "run_id": None,
                    "errors": [],
                })

    manifest = {
        "batch_name": batch_name,
        "batch_id": batch_name,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "started_at": None,
        "ended_at": None,
        "git_commit": git_commit(),
        "retrieval_mode": retrieval_mode,
        "repeat": repeat,
        "providers": providers,
        "n_prompts": len(prompts),
        "jobs": jobs,
    }
    write_manifest(manifest)
    return manifest


def load_or_create_manifest(
    batch_name: str,
    prompts: list[dict],
    providers: list[str],
    repeat: int,
    retrieval_mode: str,
) -> dict[str, Any]:
    path = manifest_path(batch_name)
    if path.exists():
        return load_manifest(batch_name)
    return create_manifest(batch_name, prompts, providers, repeat, retrieval_mode)


def run_manifest(
    manifest: dict[str, Any],
    save_mode: str = "file",
    resume: bool = True,
) -> dict[str, Any]:
    manifest["started_at"] = manifest.get("started_at") or datetime.now(timezone.utc).isoformat()
    batch_id = manifest["batch_id"]
    total = len(manifest["jobs"])

    for idx, job in enumerate(manifest["jobs"], start=1):
        if resume and job.get("status") not in {None, "pending"}:
            continue

        prompt = job["prompt"]
        provider = job["provider"]
        retrieval_mode = job.get("retrieval_mode") or manifest.get("retrieval_mode", "web_search")
        print(
            f"[{idx}/{total}] {prompt['id']} x {provider} "
            f"attempt{job['attempt_no']} {retrieval_mode} ... ",
            end="",
            flush=True,
        )

        response = run_with_retry(
            prompt,
            provider,
            attempt_no=int(job["attempt_no"]),
            retrieval_mode=retrieval_mode,
            batch_id=batch_id,
        )
        response = apply_validation(response)
        path, run_id = save_with_mode(response, mode=save_mode)

        job["status"] = response.validation_status
        job["errors"] = response.validation_errors
        job["path"] = path
        job["run_id"] = run_id
        job["latency_ms"] = response.latency_ms
        job["n_searched"] = len(response.searched_sources)
        job["n_cited"] = len(response.cited_sources)
        job["tokens"] = response.usage.total_tokens if response.usage else 0
        job["cost"] = response.usage.total_cost if response.usage else 0.0
        job["timestamp"] = response.timestamp
        write_manifest(manifest)

        if response.validation_status == "ok":
            print(f"OK -> {path or 'db'}")
        else:
            error_text = "; ".join(response.validation_errors) or response.error or "unknown"
            print(f"{response.validation_status.upper()} ({error_text[:120]}) -> {path or 'db'}")

    manifest["ended_at"] = datetime.now(timezone.utc).isoformat()
    write_manifest(manifest)
    return batch_summary(manifest)


def batch_summary(manifest: dict[str, Any]) -> dict[str, Any]:
    status_counts = Counter(job.get("status", "pending") for job in manifest["jobs"])
    provider_counts: dict[str, Counter] = defaultdict(Counter)
    total_tokens = 0
    total_cost = 0.0
    for job in manifest["jobs"]:
        provider_counts[job["provider"]][job.get("status", "pending")] += 1
        total_tokens += int(job.get("tokens") or 0)
        total_cost += float(job.get("cost") or 0.0)
    return {
        "batch_name": manifest["batch_name"],
        "status_counts": dict(status_counts),
        "provider_counts": {provider: dict(counts) for provider, counts in provider_counts.items()},
        "total_tokens": total_tokens,
        "total_cost": round(total_cost, 6),
        "manifest_path": str(manifest_path(manifest["batch_name"])),
    }
