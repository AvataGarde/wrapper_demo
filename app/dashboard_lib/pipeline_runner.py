from __future__ import annotations

import os
import subprocess
import sys
from datetime import date
from dataclasses import dataclass
from pathlib import Path

from app.dashboard_lib.package_loader import DashboardPackage, PROJECT_ROOT
from app.dashboard_lib.week_metadata import calendar_week_bounds


DEFAULT_PYTHON = Path(os.environ.get("LLM_AUDIT_PYTHON") or sys.executable)


@dataclass(frozen=True)
class CommandSpec:
    label: str
    command: tuple[str, ...]
    executable: bool
    disabled_reason: str = ""
    requires_live_confirmation: bool = False

    @property
    def printable(self) -> str:
        return " ".join(f'"{part}"' if " " in part else part for part in self.command)

    @property
    def portable_printable(self) -> str:
        parts: list[str] = []
        project_root = str(PROJECT_ROOT.resolve())
        for index, part in enumerate(self.command):
            value = str(part)
            if index == 0:
                value = "python"
            elif value.startswith(project_root):
                value = str(Path(value).resolve().relative_to(PROJECT_ROOT.resolve()))
            elif "\\outputs\\" in value or "/outputs/" in value:
                try:
                    path = Path(value).resolve()
                    value = str(path.relative_to(PROJECT_ROOT.resolve()))
                except Exception:
                    pass
            value = value.replace("\\", "/")
            parts.append(f'"{value}"' if " " in value else value)
        return " ".join(parts)


def _label_for(package: DashboardPackage) -> str:
    return package.label.replace('"', "'")


def previous_baseline_candidates_for_date(
    packages: list[DashboardPackage],
    week_date: date,
) -> list[DashboardPackage]:
    target_period_start, _ = calendar_week_bounds(week_date)
    return [item for item in packages if item.week.period_start < target_period_start]


def build_report_only_command(
    package: DashboardPackage,
    *,
    previous_package: DashboardPackage | None = None,
    python_executable: Path = DEFAULT_PYTHON,
) -> CommandSpec:
    command: list[str] = [
        str(python_executable),
        str(PROJECT_ROOT / "scripts" / "generate_academic_value_simulation.py"),
        "--out",
        str(package.root),
    ]
    for scope in package.batch_scope:
        command.extend([
            "--batch",
            scope.batch_name,
            str(scope.repeat_start),
            scope.enrichment_prefix,
        ])
    command.extend([
        "--source-label",
        _label_for(package),
        "--faithful-python",
        str(python_executable),
        "--embedding-model",
        str((package.manifest.get("source_data") or {}).get("embedding_model") or "all-MiniLM-L6-v2"),
        "--bootstrap-samples",
        "400",
        "--compute-faithful",
    ])
    if previous_package is not None:
        command.extend([
            "--compare-previous",
            str(previous_package.root),
            "--previous-label",
            previous_package.label,
            "--current-label",
            package.label,
        ])
    command.append("--force")
    return CommandSpec("Report-only refresh", tuple(command), executable=True)


def build_plan_preview_command(package: DashboardPackage) -> CommandSpec:
    spec = build_report_only_command(package)
    return CommandSpec("Report-only command preview", spec.command, executable=False)


def build_weekly_pipeline_command(
    package: DashboardPackage,
    *,
    mode: str,
    previous_package: DashboardPackage | None = None,
    python_executable: Path = DEFAULT_PYTHON,
) -> CommandSpec:
    return build_weekly_pipeline_command_for_date(
        package.week.run_anchor,
        mode=mode,
        previous_package=previous_package,
        current_label=package.week.short_label,
        python_executable=python_executable,
    )


def build_weekly_pipeline_command_for_date(
    week_date: str,
    *,
    mode: str,
    previous_package: DashboardPackage | None = None,
    current_label: str | None = None,
    python_executable: Path = DEFAULT_PYTHON,
) -> CommandSpec:
    if mode not in {"plan-only", "report-only", "run-live"}:
        raise ValueError(f"Unsupported weekly pipeline mode: {mode}")
    flag = f"--{mode}"
    command: list[str] = [
        str(python_executable),
        str(PROJECT_ROOT / "scripts" / "run_weekly_academic_pipeline.py"),
        "--week-date",
        week_date,
        flag,
    ]
    if previous_package is not None:
        command.extend(
            [
                "--compare-previous",
                str(previous_package.root),
                "--previous-label",
                previous_package.week.short_label,
                "--current-label",
                current_label or week_date,
            ]
        )
    command.append("--force")
    if mode == "plan-only":
        return CommandSpec("Plan-only weekly check", tuple(command), executable=True)
    if mode == "report-only":
        return CommandSpec("Report-only weekly refresh", tuple(command), executable=True)
    return CommandSpec(
        "Live provider weekly run",
        tuple(command),
        executable=True,
        requires_live_confirmation=True,
    )


def build_live_run_preview(package: DashboardPackage, *, python_executable: Path = DEFAULT_PYTHON) -> CommandSpec:
    command = build_weekly_pipeline_command(package, mode="run-live", python_executable=python_executable).command
    return CommandSpec(
        "Live provider run",
        command,
        executable=True,
        disabled_reason="Live provider API calls require explicit readiness confirmation.",
        requires_live_confirmation=True,
    )


def run_command(spec: CommandSpec, *, allow_live: bool = False) -> subprocess.CompletedProcess[str]:
    if not spec.executable:
        raise ValueError(spec.disabled_reason or "Command is disabled.")
    if "--run-live" in spec.command and not allow_live:
        raise ValueError("Live provider runs require explicit readiness confirmation.")
    return subprocess.run(
        list(spec.command),
        cwd=PROJECT_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
