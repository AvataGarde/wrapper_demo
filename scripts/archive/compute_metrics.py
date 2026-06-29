#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.analysis.metrics import (
    compute_run_metrics,
    compute_similarity_metrics,
    provider_domain_overlap,
    within_provider_stability,
)
from src.analysis.weekly import weekly_domain_counts
from src.db import get_conn, init_db, is_database_configured
from src.storage import OUTPUTS_DIR, list_runs, load


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compute source diversity and similarity metrics")
    parser.add_argument("--date")
    parser.add_argument("--provider")
    parser.add_argument("--out")
    parser.add_argument("--similarity", action="store_true")
    parser.add_argument("--db", action="store_true")
    return parser.parse_args()


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    keys = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def save_run_metrics_to_db(conn, rows: list[dict]) -> None:
    with conn.cursor() as cur:
        for row in rows:
            cur.execute(
                """
                SELECT id FROM runs
                WHERE query_id = %s AND provider = %s AND attempt_no = %s
                """,
                (row["prompt_id"], row["provider"], row["attempt_no"]),
            )
            found = cur.fetchone()
            if not found:
                continue
            run_id = found[0]
            cur.execute(
                """
                INSERT INTO metrics_run (
                    run_id, n_searched, n_cited, cited_searched_ratio, n_unique_domains,
                    domain_shannon_entropy, domain_hhi, effective_number_of_domains,
                    category_spread, local_regional_share, mainstream_share,
                    institutional_share, metrics_json
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                ON CONFLICT (run_id) DO UPDATE
                SET n_searched = EXCLUDED.n_searched,
                    n_cited = EXCLUDED.n_cited,
                    cited_searched_ratio = EXCLUDED.cited_searched_ratio,
                    n_unique_domains = EXCLUDED.n_unique_domains,
                    domain_shannon_entropy = EXCLUDED.domain_shannon_entropy,
                    domain_hhi = EXCLUDED.domain_hhi,
                    effective_number_of_domains = EXCLUDED.effective_number_of_domains,
                    category_spread = EXCLUDED.category_spread,
                    local_regional_share = EXCLUDED.local_regional_share,
                    mainstream_share = EXCLUDED.mainstream_share,
                    institutional_share = EXCLUDED.institutional_share,
                    metrics_json = EXCLUDED.metrics_json
                """,
                (
                    run_id,
                    row["n_searched"],
                    row["n_cited"],
                    row["cited_searched_ratio"],
                    row["n_unique_domains"],
                    row["domain_shannon_entropy"],
                    row["domain_hhi"],
                    row["effective_number_of_domains"],
                    row["category_spread"],
                    row["local_regional_share"],
                    row["mainstream_share"],
                    row["institutional_share"],
                    json.dumps(row),
                ),
            )


def main() -> int:
    args = parse_args()
    paths = list_runs(date=args.date, provider=args.provider)
    if not paths:
        print("No runs found.")
        return 1

    responses = [load(path) for path in paths]
    out_dir = Path(args.out) if args.out else OUTPUTS_DIR / f"metrics_{args.date or 'all'}"
    run_rows = [compute_run_metrics(response) for response in responses]
    write_csv(out_dir / "metrics_run.csv", run_rows)
    write_csv(out_dir / "provider_domain_overlap.csv", provider_domain_overlap(responses))
    write_csv(out_dir / "within_provider_stability.csv", within_provider_stability(responses))
    write_csv(out_dir / "metrics_weekly.csv", weekly_domain_counts(responses))

    if args.similarity:
        similarity_rows = [compute_similarity_metrics(response) for response in responses]
        write_csv(out_dir / "similarity_metrics.csv", similarity_rows)

    if args.db:
        if not is_database_configured():
            raise SystemExit("Database is not configured.")
        conn = get_conn()
        try:
            init_db(conn=conn)
            save_run_metrics_to_db(conn, run_rows)
            conn.commit()
        finally:
            conn.close()

    print(f"Metrics written to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
