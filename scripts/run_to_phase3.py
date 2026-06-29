#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.collection.providers import dedupe_providers
from src.collection.runner import load_manifest, load_or_create_manifest, manifest_path, run_manifest
from src.cost_estimation import average_provider_costs_from_paths, load_cost_profile
from src.prompts import filter_prompts, get_prompt, load_prompts
from src.storage import OUTPUTS_DIR, export_excel, list_runs
from src.wrapper import PROVIDERS


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run collection through Phase 3 source evidence enrichment"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--prompt", metavar="PROMPT_ID")
    group.add_argument("--topic", metavar="TOPIC")
    group.add_argument("--all", action="store_true")
    parser.add_argument("--provider", nargs="+", choices=list(PROVIDERS.keys()))
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--retrieval-mode", choices=["web_search", "no_search"], default="web_search")
    parser.add_argument("--batch-name")
    parser.add_argument("--save", choices=["file", "db", "both"], default="both")
    parser.add_argument("--export", action="store_true")
    parser.add_argument("--profile", default="official_week1_2026_06_09")
    parser.add_argument("--max-cost", type=float)
    parser.add_argument(
        "--source-role",
        choices=["cited", "searched", "both"],
        default="both",
        help="Phase 3 source pool(s) to enrich. 'both' writes separate cited and searched JSONL files.",
    )
    parser.add_argument("--no-fetch", action="store_true", help="Do not fetch source pages during enrichment")
    parser.add_argument("--fetch-timeout", type=int, default=12)
    parser.add_argument("--robots-timeout", type=int, default=6)
    parser.add_argument("--progress-every", type=int, default=100)
    parser.add_argument("--commit-every", type=int, default=50)
    parser.add_argument("--no-resume-enrichment", action="store_true")
    parser.add_argument("--skip-enrichment", action="store_true")
    parser.add_argument("--skip-audit", action="store_true")
    parser.add_argument(
        "--run-faithful-diversity-analysis",
        action="store_true",
        help="After cited+searched enrichment, compute Faithful/Diversity metrics and integrated report artifacts.",
    )
    parser.add_argument("--faithful-diversity-out", type=Path)
    parser.add_argument("--faithful-diversity-embedding-model", default="all-MiniLM-L6-v2")
    parser.add_argument("--faithful-diversity-hash-embeddings", action="store_true")
    parser.add_argument("--faithful-diversity-db", action="store_true")
    parser.add_argument("--faithful-diversity-embedding-cache-db", action="store_true")
    parser.add_argument("--faithful-diversity-bootstrap-samples", type=int, default=400)
    parser.add_argument(
        "--run-live",
        action="store_true",
        help="Actually call provider APIs. Without this flag, only print the plan.",
    )
    return parser.parse_args()


def select_prompts(args: argparse.Namespace) -> list[dict]:
    if args.all:
        return load_prompts()
    if args.topic:
        prompts = filter_prompts(topic=args.topic)
        if not prompts:
            raise SystemExit(f"No prompts found for topic '{args.topic}'")
        return prompts
    return [get_prompt(args.prompt)]


def scope_args(args: argparse.Namespace) -> list[str]:
    if args.all:
        return ["--all"]
    if args.topic:
        return ["--topic", args.topic]
    return ["--prompt", args.prompt]


def default_batch_name() -> str:
    return f"phase3-{datetime.now(timezone.utc).strftime('%Y-%m-%d')}"


def safe_name(value: str) -> str:
    return value.replace("\\", "-").replace("/", "-").replace(":", "-").replace(" ", "_")


def run_command(command: list[str], allow_failure: bool = False) -> int:
    print("+ " + " ".join(command), flush=True)
    completed = subprocess.run(command, cwd=PROJECT_ROOT)
    if completed.returncode and not allow_failure:
        raise SystemExit(completed.returncode)
    return completed.returncode


def avg_provider_costs(profile_name: str) -> dict[str, float]:
    profile = load_cost_profile(profile_name)
    history_dates = list(profile.get("history_dates") or [])
    if not history_dates and profile.get("history_date"):
        history_dates = [profile["history_date"]]
    paths = []
    if history_dates:
        for history_date in history_dates:
            paths.extend(list_runs(date=history_date))
    else:
        paths = list_runs()
    return average_provider_costs_from_paths(paths, profile=profile)


def estimate_existing_manifest_or_fail(args: argparse.Namespace, manifest: dict) -> None:
    costs = avg_provider_costs(args.profile)
    pending = [
        job for job in manifest.get("jobs", [])
        if job.get("status") in {None, "pending"}
    ]
    estimated = sum(costs.get(job.get("provider"), 0.0) for job in pending)
    print("")
    print("Existing batch cost estimate")
    print(f"- Pending jobs: {len(pending)}")
    print(f"- Estimated pending cost: ${estimated:.2f}")
    print(f"- Cost basis: official billing profile when available; token rates/profile fallback otherwise")
    if args.max_cost is not None and estimated > args.max_cost:
        raise SystemExit(f"Budget exceeded: estimated ${estimated:.2f} > ${args.max_cost:.2f}")


def estimate_or_fail(args: argparse.Namespace, providers: list[str], manifest: dict | None = None) -> None:
    if manifest is not None:
        estimate_existing_manifest_or_fail(args, manifest)
        return
    command = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "estimate_batch_cost.py"),
        *scope_args(args),
        "--provider",
        *providers,
        "--repeat",
        str(args.repeat),
        "--profile",
        args.profile,
    ]
    if args.max_cost is not None:
        command.extend(["--max-cost", str(args.max_cost)])
    code = run_command(command, allow_failure=True)
    if code:
        raise SystemExit(code)


def enrichment_roles(source_role: str) -> list[str]:
    return ["cited", "searched"] if source_role == "both" else [source_role]


def run_enrichment(args: argparse.Namespace, batch_name: str, role: str) -> dict:
    stem = f"enrichment_{safe_name(batch_name)}_{role}_full"
    jsonl_path = OUTPUTS_DIR / f"{stem}.jsonl"
    report_path = OUTPUTS_DIR / f"{stem}_report.md"
    summary_path = OUTPUTS_DIR / f"{stem}_summary.json"

    command = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "enrich_sources.py"),
        "--batch-name",
        batch_name,
        "--source-role",
        role,
        "--out",
        str(jsonl_path),
        "--fetch-timeout",
        str(args.fetch_timeout),
        "--robots-timeout",
        str(args.robots_timeout),
        "--commit-every",
        str(args.commit_every),
        "--progress-every",
        str(args.progress_every),
    ]
    if args.save in {"db", "both"}:
        command.append("--db")
    if args.no_fetch:
        command.append("--no-fetch")
    if not args.no_resume_enrichment:
        command.append("--resume")
    run_command(command)

    if not args.skip_audit:
        run_command([
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "audit_enrichment.py"),
            str(jsonl_path),
            "--out",
            str(report_path),
            "--json-out",
            str(summary_path),
        ])

    return {
        "role": role,
        "jsonl": str(jsonl_path),
        "report": str(report_path) if report_path.exists() else None,
        "summary": str(summary_path) if summary_path.exists() else None,
    }


def run_faithful_diversity_analysis(args: argparse.Namespace, batch_name: str, phase3_outputs: list[dict]) -> dict:
    outputs_by_role = {item.get("role"): item for item in phase3_outputs}
    cited = outputs_by_role.get("cited", {}).get("jsonl")
    searched = outputs_by_role.get("searched", {}).get("jsonl")
    if not cited or not searched:
        raise SystemExit(
            "Faithful/Diversity analysis requires both cited and searched enrichment JSONL. "
            "Use --source-role both or provide a batch whose Phase 3 outputs include both roles."
        )
    analysis_out = args.faithful_diversity_out or OUTPUTS_DIR / f"faithful_diversity_{safe_name(batch_name)}"
    compute_command = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "compute_faithful_diversity.py"),
        "--cited",
        cited,
        "--searched",
        searched,
        "--out",
        str(analysis_out),
        "--embedding-model",
        args.faithful_diversity_embedding_model,
    ]
    if args.faithful_diversity_hash_embeddings:
        compute_command.append("--hash-embeddings")
    if args.faithful_diversity_db:
        compute_command.append("--db")
    if args.faithful_diversity_embedding_cache_db:
        compute_command.append("--embedding-cache-db")
    run_command(compute_command)

    integrated_command = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "generate_faithful_diversity_integrated_report.py"),
        "--input",
        str(analysis_out),
        "--cited",
        cited,
        "--searched",
        searched,
        "--bootstrap-samples",
        str(args.faithful_diversity_bootstrap_samples),
    ]
    run_command(integrated_command)
    return {
        "metrics_dir": str(analysis_out),
        "cited_jsonl": cited,
        "searched_jsonl": searched,
        "integrated_report": str(analysis_out / "reports" / "faithful_diversity_integrated_analysis.md"),
        "artifact_manifest": str(analysis_out / "faithful_diversity_artifact_manifest.json"),
    }


def main() -> int:
    args = parse_args()
    if args.save == "db":
        raise SystemExit("Phase 3 needs JSON run paths from collection; use --save file or --save both.")

    prompts = select_prompts(args)
    providers, duplicates = dedupe_providers(args.provider or list(PROVIDERS.keys()))
    if duplicates:
        print(
            "Warning: duplicate providers ignored: "
            + ", ".join(duplicates)
            + ". Use --repeat for intentional repeated sampling."
        )

    batch_name = args.batch_name or default_batch_name()
    existing_manifest = load_manifest(batch_name) if manifest_path(batch_name).exists() else None
    if existing_manifest is not None:
        providers = sorted({job["provider"] for job in existing_manifest.get("jobs", [])})
        planned_calls = len(existing_manifest.get("jobs", []))
        pending_calls = sum(
            1 for job in existing_manifest.get("jobs", [])
            if job.get("status") in {None, "pending"}
        )
    else:
        planned_calls = len(prompts) * len(providers) * args.repeat
        pending_calls = planned_calls
    print("Phase 3 pipeline plan")
    print(f"- Batch name: {batch_name}")
    print(f"- Prompts: {len(prompts) if existing_manifest is None else existing_manifest.get('n_prompts', 'manifest')}")
    print(f"- Providers: {', '.join(providers)}")
    print(f"- Repeat: {args.repeat}")
    print(f"- Planned provider calls: {planned_calls}")
    print(f"- Pending provider calls: {pending_calls}")
    print(f"- Save mode: {args.save}")
    print(f"- Source roles: {', '.join(enrichment_roles(args.source_role))}")
    print(f"- Fetch pages: {not args.no_fetch}")

    estimate_or_fail(args, providers, manifest=existing_manifest)

    if not args.run_live:
        print("")
        print("Dry run only. Add --run-live to call provider APIs and run Phase 3 enrichment.")
        return 0

    manifest = existing_manifest or load_or_create_manifest(
        batch_name=batch_name,
        prompts=prompts,
        providers=providers,
        repeat=args.repeat,
        retrieval_mode=args.retrieval_mode,
    )
    collection_summary = run_manifest(manifest, save_mode=args.save, resume=True)
    paths = [job.get("path") for job in manifest.get("jobs", []) if job.get("path")]

    excel_path = None
    if args.export and paths:
        excel_path = export_excel(
            paths=paths,
            topic=args.topic or ("all" if args.all else args.prompt),
            providers=providers,
        )
        print(f"Excel exported -> {excel_path}")

    phase3_outputs = []
    if not args.skip_enrichment:
        for role in enrichment_roles(args.source_role):
            phase3_outputs.append(run_enrichment(args, batch_name=batch_name, role=role))

    faithful_diversity = None
    if args.run_faithful_diversity_analysis:
        faithful_diversity = run_faithful_diversity_analysis(args, batch_name, phase3_outputs)

    summary = {
        "batch_name": batch_name,
        "planned_calls": planned_calls,
        "collection": collection_summary,
        "excel_path": excel_path,
        "phase3_outputs": phase3_outputs,
        "faithful_diversity": faithful_diversity,
    }
    summary_path = OUTPUTS_DIR / f"phase3_pipeline_{safe_name(batch_name)}_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Pipeline summary -> {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
