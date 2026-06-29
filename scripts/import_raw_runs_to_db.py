#!/usr/bin/env python3
"""Import saved provider response JSON files into PostgreSQL."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.db import get_conn, init_db
from src.storage import OUTPUTS_DIR, load, save_to_db


RESPONSE_FILE_RE = re.compile(r"^.+__[^_]+__attempt\d+\.json$")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Import raw provider response JSON files into PostgreSQL."
    )
    parser.add_argument(
        "paths",
        nargs="*",
        help="Optional explicit response JSON paths. Defaults to outputs/<date>/*__*__attempt*.json.",
    )
    parser.add_argument(
        "--date",
        action="append",
        default=[],
        help="Date directory under outputs to import. May be repeated.",
    )
    parser.add_argument("--provider", help="Only import one provider.")
    parser.add_argument("--dry-run", action="store_true", help="Print candidate count without writing DB rows.")
    parser.add_argument("--fail-fast", action="store_true", help="Stop on the first ingestion error.")
    parser.add_argument("--progress-every", type=int, default=100, help="Progress print interval.")
    return parser.parse_args()


def _is_response_file(path: Path, provider: str | None = None) -> bool:
    if not RESPONSE_FILE_RE.match(path.name):
        return False
    if provider and f"__{provider}__" not in path.name:
        return False
    return True


def discover_response_paths(
    *,
    outputs_dir: Path = OUTPUTS_DIR,
    dates: list[str] | None = None,
    provider: str | None = None,
    explicit_paths: list[str] | None = None,
) -> list[Path]:
    if explicit_paths:
        paths = [Path(path).expanduser().resolve() for path in explicit_paths]
        return sorted(path for path in paths if _is_response_file(path, provider))

    search_dirs: list[Path] = []
    if dates:
        for date in dates:
            candidate = Path(date)
            search_dirs.append(candidate if candidate.is_absolute() else outputs_dir / date)
    else:
        search_dirs = [
            path
            for path in sorted(outputs_dir.iterdir())
            if path.is_dir() and re.match(r"^\d{4}-\d{2}-\d{2}$", path.name)
        ]

    paths: list[Path] = []
    for directory in search_dirs:
        if not directory.exists():
            continue
        paths.extend(
            path
            for path in sorted(directory.glob("*.json"))
            if _is_response_file(path, provider)
        )
    return sorted(paths)


def main() -> int:
    args = parse_args()
    paths = discover_response_paths(
        dates=args.date,
        provider=args.provider,
        explicit_paths=args.paths,
    )
    if not paths:
        print("No provider response JSON files found to import.")
        return 1

    print(f"Candidate response JSON files: {len(paths)}")
    if args.dry_run:
        for path in paths[:20]:
            print(path)
        if len(paths) > 20:
            print(f"... {len(paths) - 20} more")
        return 0

    ok = 0
    failed = 0
    conn = get_conn()
    try:
        init_db(conn=conn)
        for path in paths:
            try:
                response = load(str(path))
                run_id = save_to_db(response, conn=conn)
                ok += 1
                if args.progress_every and ok % args.progress_every == 0:
                    print(f"Imported {ok}/{len(paths)} response JSON files; latest run_id={run_id}")
            except Exception as exc:
                failed += 1
                print(f"FAIL {path}: {exc}")
                if args.fail_fast:
                    raise
    finally:
        conn.close()

    print(f"Done. imported={ok} failed={failed} total={len(paths)}")
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
