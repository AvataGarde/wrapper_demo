from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from app.dashboard_lib.week_metadata import WeekMetadata, metadata_for_package_name, sort_key_for_package


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PACKAGE_ROOT = PROJECT_ROOT / "outputs"


def package_root() -> Path:
    value = os.environ.get("LLM_AUDIT_PACKAGE_ROOT")
    return Path(value).expanduser().resolve() if value else DEFAULT_PACKAGE_ROOT.resolve()


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _int(value: Any, default: int = 0) -> int:
    try:
        if value is None or value == "":
            return default
        return int(float(value))
    except Exception:
        return default


def _float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except Exception:
        return default


@dataclass(frozen=True)
class BatchScope:
    batch_name: str
    repeat_start: int
    enrichment_prefix: str
    logical_repeats: tuple[int, ...]


@dataclass(frozen=True)
class DashboardPackage:
    root: Path
    manifest: dict[str, Any]

    @property
    def name(self) -> str:
        return self.root.name

    @property
    def label(self) -> str:
        source_data = self.manifest.get("source_data") or {}
        return str(source_data.get("label") or self.name.replace("academic_value_simulation_", ""))

    @property
    def week(self) -> WeekMetadata:
        return metadata_for_package_name(self.name, self.label)

    @property
    def display_label(self) -> str:
        return self.week.display_label

    @property
    def period_label(self) -> str:
        return self.week.period_label

    @property
    def generated_at(self) -> str:
        return str(self.manifest.get("generated_at") or "")

    @property
    def pipeline_summary(self) -> dict[str, Any]:
        return self.manifest.get("pipeline_summary") or {}

    @property
    def counts(self) -> dict[str, Any]:
        return self.manifest.get("counts") or {}

    @property
    def reports(self) -> list[str]:
        return [str(item) for item in self.manifest.get("reports") or []]

    @property
    def charts(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self.manifest.get("charts") or []]

    @property
    def data_files(self) -> list[str]:
        return [str(item) for item in self.manifest.get("data_files") or []]

    @property
    def review_inputs(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self.manifest.get("review_inputs") or []]

    @property
    def planned_cells(self) -> int:
        return _int(self.pipeline_summary.get("planned_cells"))

    @property
    def source_occurrences(self) -> int:
        return _int(self.pipeline_summary.get("source_occurrences"))

    @property
    def unknown_domains(self) -> int:
        return _int(self.pipeline_summary.get("unknown_domains"))

    @property
    def total_cost(self) -> float:
        return _float(
            self.pipeline_summary.get("official_total_cost_usd")
            or self.pipeline_summary.get("total_cost")
        )

    @property
    def status_counts(self) -> dict[str, int]:
        raw = self.pipeline_summary.get("status_counts") or {}
        return {str(key): _int(value) for key, value in raw.items()}

    @property
    def enrichment_records(self) -> dict[str, int]:
        raw = self.pipeline_summary.get("enrichment_records") or {}
        return {str(key): _int(value) for key, value in raw.items()}

    @property
    def batch_scope(self) -> list[BatchScope]:
        scopes: list[BatchScope] = []
        for item in _as_list(self.manifest.get("batch_scope")):
            if not isinstance(item, dict):
                continue
            batch_name = str(item.get("batch_name") or "")
            if not batch_name:
                continue
            logical_repeats = tuple(_int(value) for value in _as_list(item.get("logical_repeats")))
            scopes.append(
                BatchScope(
                    batch_name=batch_name,
                    repeat_start=_int(item.get("repeat_start"), 1),
                    enrichment_prefix=str(item.get("enrichment_prefix") or batch_name),
                    logical_repeats=logical_repeats,
                )
            )
        return scopes


def load_package(path: Path) -> DashboardPackage:
    root = path.expanduser().resolve()
    manifest_path = root / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(manifest_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return DashboardPackage(root=root, manifest=manifest)


def discover_packages(root: Path | None = None) -> list[DashboardPackage]:
    base = (root or package_root()).resolve()
    packages: list[DashboardPackage] = []
    if not base.exists():
        return packages
    for manifest in sorted(base.glob("academic_value_simulation*/manifest.json")):
        try:
            packages.append(load_package(manifest.parent))
        except Exception:
            continue
    return sorted(packages, key=sort_key_for_package)


def package_manifest_signature(root: Path | None = None) -> tuple[tuple[str, int, int], ...]:
    """Small cache key that changes when dashboard package manifests change."""
    base = (root or package_root()).resolve()
    if not base.exists():
        return ()
    signature: list[tuple[str, int, int]] = []
    for manifest in sorted(base.glob("academic_value_simulation*/manifest.json")):
        try:
            stat = manifest.stat()
            relative = str(manifest.relative_to(base)).replace("\\", "/")
            signature.append((relative, int(stat.st_mtime_ns), int(stat.st_size)))
        except OSError:
            continue
    return tuple(signature)


def safe_artifact_path(package: DashboardPackage, relative_path: str | Path) -> Path:
    rel = Path(str(relative_path))
    candidate = rel.resolve() if rel.is_absolute() else (package.root / rel).resolve()
    try:
        candidate.relative_to(package.root.resolve())
    except ValueError as exc:
        raise ValueError(f"Artifact path escapes package: {relative_path}") from exc
    return candidate


def artifact_exists(package: DashboardPackage, relative_path: str | Path) -> bool:
    try:
        return safe_artifact_path(package, relative_path).exists()
    except ValueError:
        return False


def read_text_artifact(package: DashboardPackage, relative_path: str | Path) -> str:
    return safe_artifact_path(package, relative_path).read_text(encoding="utf-8")


def load_csv_artifact(
    package: DashboardPackage,
    relative_path: str | Path,
    *,
    nrows: int | None = None,
) -> pd.DataFrame:
    path = safe_artifact_path(package, relative_path)
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    return pd.read_csv(path, nrows=nrows)


def package_summary_rows(packages: list[DashboardPackage]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for package in packages:
        rows.append(
            {
                "package": package.label,
                "week": package.period_label,
                "collection": package.week.collection_label,
                "directory": package.name,
                "generated_at": package.generated_at,
                "planned_cells": package.planned_cells,
                "ok": package.status_counts.get("ok", 0),
                "partial": package.status_counts.get("partial", 0),
                "failed": package.status_counts.get("failed", 0),
                "unknown_domains": package.unknown_domains,
                "source_occurrences": package.source_occurrences,
                "reports": _int(package.counts.get("reports")),
                "charts": _int(package.counts.get("charts")),
                "data_files": _int(package.counts.get("data_files")),
                "review_inputs": _int(package.counts.get("review_inputs")),
            }
        )
    return rows
