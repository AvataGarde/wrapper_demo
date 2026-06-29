from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from app.dashboard_lib.package_loader import load_package
from app.dashboard_lib.pipeline_runner import (
    build_live_run_preview,
    build_report_only_command,
    build_weekly_pipeline_command,
    previous_baseline_candidates_for_date,
    run_command,
)


def write_manifest(root: Path, *, batch_scope) -> None:
    root.mkdir(parents=True)
    manifest = {
        "schema_version": 1,
        "generated_at": "2026-06-27T10:00:00+00:00",
        "source_data": {"label": root.name, "embedding_model": "all-MiniLM-L6-v2"},
        "pipeline_summary": {"planned_cells": 1200, "status_counts": {"ok": 1}},
        "batch_scope": batch_scope,
        "reports": [],
        "charts": [],
        "data_files": [],
        "review_inputs": [],
        "counts": {"reports": 0, "charts": 0, "data_files": 0, "review_inputs": 0},
    }
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_report_only_command_has_no_provider_collection(tmp_path):
    write_manifest(
        tmp_path / "academic_value_simulation_2026-06-08_2026-06-09",
        batch_scope=[
            {"batch_name": "phase3-2026-06-08", "repeat_start": 1, "logical_repeats": [1, 2, 3]},
            {"batch_name": "phase3-2026-06-09-r4", "repeat_start": 4, "logical_repeats": [4]},
        ],
    )
    package = load_package(tmp_path / "academic_value_simulation_2026-06-08_2026-06-09")

    spec = build_report_only_command(package)
    command = list(spec.command)

    assert spec.executable is True
    assert "generate_academic_value_simulation.py" in command[1]
    assert "run_to_phase3.py" not in " ".join(command)
    assert "--run-live" not in command
    first_batch = command.index("--batch")
    second_batch = command.index("--batch", first_batch + 1)
    assert command[first_batch + 1:first_batch + 4] == ["phase3-2026-06-08", "1", "phase3-2026-06-08"]
    assert command[second_batch + 1:second_batch + 4] == ["phase3-2026-06-09-r4", "4", "phase3-2026-06-09-r4"]


def test_single_batch_shape_is_preserved(tmp_path):
    write_manifest(
        tmp_path / "academic_value_simulation_2026-06-15",
        batch_scope={"batch_name": "phase3-2026-06-15", "repeat_start": 1, "logical_repeats": [1, 2, 3, 4]},
    )
    package = load_package(tmp_path / "academic_value_simulation_2026-06-15")

    spec = build_report_only_command(package)
    command = list(spec.command)

    assert command.count("--batch") == 1
    batch_index = command.index("--batch")
    assert command[batch_index + 1:batch_index + 4] == ["phase3-2026-06-15", "1", "phase3-2026-06-15"]


def test_live_run_preview_requires_confirmation(tmp_path):
    write_manifest(
        tmp_path / "academic_value_simulation_2026-06-24",
        batch_scope=[{"batch_name": "phase3-2026-06-24-1", "repeat_start": 1, "logical_repeats": [1, 2, 3]}],
    )
    package = load_package(tmp_path / "academic_value_simulation_2026-06-24")

    spec = build_live_run_preview(package)

    assert spec.executable is True
    assert spec.requires_live_confirmation is True
    assert "--run-live" in spec.command
    assert "confirmation" in spec.disabled_reason.lower()


def test_disabled_commands_are_not_executed(tmp_path):
    write_manifest(
        tmp_path / "academic_value_simulation_2026-06-24",
        batch_scope=[{"batch_name": "phase3-2026-06-24-1", "repeat_start": 1, "logical_repeats": [1]}],
    )
    package = load_package(tmp_path / "academic_value_simulation_2026-06-24")

    spec = build_live_run_preview(package)

    try:
        run_command(spec)
    except ValueError as exc:
        assert "confirmation" in str(exc).lower()
    else:
        raise AssertionError("disabled live command unexpectedly executed")


def test_weekly_pipeline_command_uses_week_anchor_and_previous_label(tmp_path):
    write_manifest(
        tmp_path / "academic_value_simulation_2026-06-15",
        batch_scope={"batch_name": "phase3-2026-06-15", "repeat_start": 1, "logical_repeats": [1]},
    )
    write_manifest(
        tmp_path / "academic_value_simulation_2026-06-24",
        batch_scope={"batch_name": "phase3-2026-06-24-1", "repeat_start": 1, "logical_repeats": [1]},
    )
    previous = load_package(tmp_path / "academic_value_simulation_2026-06-15")
    package = load_package(tmp_path / "academic_value_simulation_2026-06-24")

    spec = build_weekly_pipeline_command(package, mode="report-only", previous_package=previous)
    command = list(spec.command)

    assert "--report-only" in command
    assert command[command.index("--week-date") + 1] == "2026-06-24"
    assert command[command.index("--previous-label") + 1] == "2026-06-15"
    assert command[command.index("--current-label") + 1] == "2026-06-24"


def test_previous_baseline_candidates_are_based_on_target_week_date(tmp_path):
    for package_name in (
        "academic_value_simulation_2026-06-08_2026-06-09",
        "academic_value_simulation_2026-06-15",
        "academic_value_simulation_2026-06-24",
    ):
        write_manifest(
            tmp_path / package_name,
            batch_scope={"batch_name": f"batch-{package_name}", "repeat_start": 1, "logical_repeats": [1]},
        )
    packages = [
        load_package(tmp_path / "academic_value_simulation_2026-06-08_2026-06-09"),
        load_package(tmp_path / "academic_value_simulation_2026-06-15"),
        load_package(tmp_path / "academic_value_simulation_2026-06-24"),
    ]

    candidates_for_new_week = previous_baseline_candidates_for_date(packages, date(2026, 6, 28))
    assert [package.period_label for package in candidates_for_new_week] == [
        "2026-06-07 to 2026-06-13",
        "2026-06-14 to 2026-06-20",
        "2026-06-21 to 2026-06-27",
    ]

    candidates_for_existing_0624_week = previous_baseline_candidates_for_date(packages, date(2026, 6, 24))
    assert [package.period_label for package in candidates_for_existing_0624_week] == [
        "2026-06-07 to 2026-06-13",
        "2026-06-14 to 2026-06-20",
    ]


def test_portable_command_display_uses_relative_project_paths(tmp_path):
    write_manifest(
        tmp_path / "academic_value_simulation_2026-06-24",
        batch_scope={"batch_name": "phase3-2026-06-24-1", "repeat_start": 1, "logical_repeats": [1]},
    )
    package = load_package(tmp_path / "academic_value_simulation_2026-06-24")

    spec = build_weekly_pipeline_command(package, mode="report-only")
    display = spec.portable_printable

    assert "D:/current/wrapper_demo" not in display
    assert "D:\\current\\wrapper_demo" not in display
    assert "scripts/run_weekly_academic_pipeline.py" in display
    assert display.startswith("python ")
