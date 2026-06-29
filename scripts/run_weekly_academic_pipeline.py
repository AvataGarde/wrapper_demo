#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.storage import OUTPUTS_DIR
from src.wrapper import PROVIDERS


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROVIDERS = ["perplexity", "openai", "gemini", "anthropic"]


@dataclass(frozen=True)
class WeeklyBatchPlan:
    first_batch_name: str
    second_batch_name: str
    first_enrichment_prefix: str
    second_enrichment_prefix: str
    first_repeat: int
    second_repeat: int

    @property
    def second_repeat_start(self) -> int:
        return self.first_repeat + 1

    @property
    def logical_repeats(self) -> list[int]:
        return list(range(1, self.first_repeat + self.second_repeat + 1))


def safe_name(value: str) -> str:
    return value.replace("\\", "-").replace("/", "-").replace(":", "-").replace(" ", "_")


def default_week_date() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run the weekly two-chunk Phase 3 pipeline and generate the academic-value "
            "report package in one command."
        )
    )
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--prompt", metavar="PROMPT_ID")
    scope.add_argument("--topic", metavar="TOPIC")
    scope.add_argument("--all", action="store_true", help="Run all prompts. This is the default.")

    parser.add_argument("--week-date", default=default_week_date())
    parser.add_argument("--first-batch-name")
    parser.add_argument("--second-batch-name")
    parser.add_argument("--first-enrichment-prefix")
    parser.add_argument("--second-enrichment-prefix")
    parser.add_argument("--first-repeat", type=int, default=3)
    parser.add_argument("--second-repeat", type=int, default=1)
    parser.add_argument("--provider", nargs="+", choices=list(PROVIDERS.keys()), default=DEFAULT_PROVIDERS)
    parser.add_argument("--retrieval-mode", choices=["web_search", "no_search"], default="web_search")
    parser.add_argument("--save", choices=["file", "db", "both"], default="file")
    parser.add_argument("--export", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--source-role", choices=["cited", "searched", "both"], default="both")
    parser.add_argument("--profile", default="official_week1_2026_06_09")
    parser.add_argument(
        "--max-cost",
        type=float,
        help="Optional per-chunk budget guard forwarded to each run_to_phase3 invocation.",
    )

    parser.add_argument("--no-fetch", action="store_true")
    parser.add_argument("--fetch-timeout", type=int, default=12)
    parser.add_argument("--robots-timeout", type=int, default=6)
    parser.add_argument("--progress-every", type=int, default=100)
    parser.add_argument("--commit-every", type=int, default=50)
    parser.add_argument("--no-resume-enrichment", action="store_true")
    parser.add_argument("--skip-audit", action="store_true")

    parser.add_argument(
        "--run-live",
        action="store_true",
        help="Actually run/resume provider collection and Phase 3 enrichment before report generation.",
    )
    parser.add_argument(
        "--report-only",
        action="store_true",
        help="Skip run_to_phase3 and generate the report from existing batch manifests/enrichment JSONL.",
    )
    parser.add_argument(
        "--plan-only",
        action="store_true",
        help="Print the planned commands without running collection, enrichment, or report generation.",
    )

    parser.add_argument("--out", type=Path)
    parser.add_argument("--source-label")
    parser.add_argument("--source-description")
    parser.add_argument("--compute-faithful", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--embedding-model", default="all-MiniLM-L6-v2")
    parser.add_argument("--faithful-python", type=Path, default=Path(sys.executable))
    parser.add_argument("--hash-embeddings", action="store_true")
    parser.add_argument("--bootstrap-samples", type=int, default=400)
    parser.add_argument("--compare-previous", type=Path)
    parser.add_argument("--previous-label", default="previous")
    parser.add_argument("--current-label")
    parser.add_argument("--force", action="store_true")
    return parser.parse_args(argv)


def validate_args(args: argparse.Namespace) -> None:
    if args.first_repeat < 1:
        raise SystemExit("--first-repeat must be at least 1")
    if args.second_repeat < 1:
        raise SystemExit("--second-repeat must be at least 1")
    if args.first_repeat + args.second_repeat != 4:
        raise SystemExit(
            "Academic-value simulation currently expects exactly four logical repeats; "
            "use the default 3+1 split unless the report generator is extended."
        )
    if args.source_role != "both":
        raise SystemExit("Weekly academic reports require --source-role both.")
    if args.save == "db":
        raise SystemExit("Phase 3 report generation needs JSON run paths; use --save file or --save both.")
    if not args.report_only and not args.run_live and not args.plan_only:
        raise SystemExit("Add --run-live to execute the pipeline, --report-only to use existing outputs, or --plan-only.")


def build_weekly_batch_plan(args: argparse.Namespace) -> WeeklyBatchPlan:
    first_batch = args.first_batch_name or f"phase3-{args.week_date}-1"
    second_batch = args.second_batch_name or f"phase3-{args.week_date}-2"
    return WeeklyBatchPlan(
        first_batch_name=first_batch,
        second_batch_name=second_batch,
        first_enrichment_prefix=args.first_enrichment_prefix or safe_name(first_batch),
        second_enrichment_prefix=args.second_enrichment_prefix or safe_name(second_batch),
        first_repeat=args.first_repeat,
        second_repeat=args.second_repeat,
    )


def scope_args(args: argparse.Namespace) -> list[str]:
    if args.prompt:
        return ["--prompt", args.prompt]
    if args.topic:
        return ["--topic", args.topic]
    return ["--all"]


def default_report_out(args: argparse.Namespace) -> Path:
    return OUTPUTS_DIR / f"academic_value_simulation_{safe_name(args.week_date)}"


def default_source_label(args: argparse.Namespace, plan: WeeklyBatchPlan) -> str:
    return f"{args.week_date} weekly {len(plan.logical_repeats)}-repeat package"


def default_source_description(args: argparse.Namespace, plan: WeeklyBatchPlan) -> str:
    return (
        f"This package uses {plan.first_batch_name} for logical repeats "
        f"1-{plan.first_repeat} and {plan.second_batch_name} for logical repeat "
        f"{plan.second_repeat_start}. It rebuilds source/category, enrichment, "
        "Faithful/Diversity metrics, charts, CSVs, and Markdown reports from the weekly batch outputs."
    )


def build_phase3_command(args: argparse.Namespace, batch_name: str, repeat: int) -> list[str]:
    command = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "run_to_phase3.py"),
        *scope_args(args),
        "--provider",
        *args.provider,
        "--repeat",
        str(repeat),
        "--retrieval-mode",
        args.retrieval_mode,
        "--batch-name",
        batch_name,
        "--save",
        args.save,
        "--source-role",
        args.source_role,
        "--profile",
        args.profile,
        "--fetch-timeout",
        str(args.fetch_timeout),
        "--robots-timeout",
        str(args.robots_timeout),
        "--progress-every",
        str(args.progress_every),
        "--commit-every",
        str(args.commit_every),
    ]
    if args.export:
        command.append("--export")
    if args.max_cost is not None:
        command.extend(["--max-cost", str(args.max_cost)])
    if args.no_fetch:
        command.append("--no-fetch")
    if args.no_resume_enrichment:
        command.append("--no-resume-enrichment")
    if args.skip_audit:
        command.append("--skip-audit")
    if args.run_live:
        command.append("--run-live")
    return command


def build_academic_report_command(args: argparse.Namespace, plan: WeeklyBatchPlan) -> list[str]:
    out_dir = args.out or default_report_out(args)
    command = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "generate_academic_value_simulation.py"),
        "--out",
        str(out_dir),
        "--batch",
        plan.first_batch_name,
        "1",
        plan.first_enrichment_prefix,
        "--batch",
        plan.second_batch_name,
        str(plan.second_repeat_start),
        plan.second_enrichment_prefix,
        "--source-label",
        args.source_label or default_source_label(args, plan),
        "--source-description",
        args.source_description or default_source_description(args, plan),
        "--faithful-python",
        str(args.faithful_python),
        "--embedding-model",
        args.embedding_model,
        "--bootstrap-samples",
        str(args.bootstrap_samples),
    ]
    if args.compute_faithful:
        command.append("--compute-faithful")
    if args.hash_embeddings:
        command.append("--hash-embeddings")
    if args.compare_previous:
        command.extend(["--compare-previous", str(args.compare_previous)])
        command.extend(["--previous-label", args.previous_label])
    if args.current_label:
        command.extend(["--current-label", args.current_label])
    if args.force:
        command.append("--force")
    return command


def printable_command(command: list[str]) -> str:
    return " ".join(f'"{part}"' if " " in part else part for part in command)


def run_command(command: list[str]) -> None:
    print("+ " + printable_command(command), flush=True)
    subprocess.run(command, cwd=PROJECT_ROOT, check=True)


def write_summary(args: argparse.Namespace, plan: WeeklyBatchPlan, commands: list[list[str]]) -> Path:
    out_dir = args.out or default_report_out(args)
    summary = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "week_date": args.week_date,
        "output_dir": str(out_dir),
        "batch_plan": {
            "first_batch_name": plan.first_batch_name,
            "second_batch_name": plan.second_batch_name,
            "first_repeat": plan.first_repeat,
            "second_repeat": plan.second_repeat,
            "second_repeat_start": plan.second_repeat_start,
            "logical_repeats": plan.logical_repeats,
            "first_enrichment_prefix": plan.first_enrichment_prefix,
            "second_enrichment_prefix": plan.second_enrichment_prefix,
        },
        "report_only": bool(args.report_only),
        "compute_faithful": bool(args.compute_faithful),
        "commands": [command for command in commands],
    }
    summary_path = OUTPUTS_DIR / f"weekly_academic_pipeline_{safe_name(args.week_date)}_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary_path


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    validate_args(args)
    plan = build_weekly_batch_plan(args)
    commands: list[list[str]] = []
    if not args.report_only:
        commands.append(build_phase3_command(args, plan.first_batch_name, plan.first_repeat))
        commands.append(build_phase3_command(args, plan.second_batch_name, plan.second_repeat))
    commands.append(build_academic_report_command(args, plan))

    print("Weekly academic pipeline plan")
    print(f"- Week date: {args.week_date}")
    print(f"- First batch: {plan.first_batch_name} (repeat={plan.first_repeat}, logical repeats 1-{plan.first_repeat})")
    print(f"- Second batch: {plan.second_batch_name} (repeat={plan.second_repeat}, logical repeat starts at {plan.second_repeat_start})")
    print(f"- Report output: {args.out or default_report_out(args)}")
    print(f"- Compute faithful/diversity: {args.compute_faithful}")
    for command in commands:
        print("+ " + printable_command(command))

    if args.plan_only:
        return 0

    for command in commands:
        run_command(command)
    summary_path = write_summary(args, plan, commands)
    print(f"Weekly pipeline summary -> {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
