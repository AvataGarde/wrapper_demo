from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path


@dataclass(frozen=True)
class WeekMetadata:
    package_name: str
    period_start: date
    period_end: date
    collection_label: str
    run_anchor: str

    @property
    def period_label(self) -> str:
        return f"{self.period_start.isoformat()} to {self.period_end.isoformat()}"

    @property
    def display_label(self) -> str:
        return f"{self.period_label} (collected {self.collection_label})"

    @property
    def short_label(self) -> str:
        return self.run_anchor or self.period_start.isoformat()


SUNDAY_WEEK_START = 6


KNOWN_WEEK_METADATA: dict[str, tuple[str, str, str, str]] = {
    "academic_value_simulation_2026-06-08_2026-06-09": (
        "2026-06-07",
        "2026-06-13",
        "2026-06-08/09 batches",
        "2026-06-08",
    ),
    "academic_value_simulation_2026-06-15": (
        "2026-06-14",
        "2026-06-20",
        "2026-06-15 batch",
        "2026-06-15",
    ),
    "academic_value_simulation_2026-06-24": (
        "2026-06-21",
        "2026-06-27",
        "2026-06-24/25 package",
        "2026-06-24",
    ),
}


def _parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def calendar_week_bounds(anchor: date) -> tuple[date, date]:
    days_since_sunday = (anchor.weekday() - SUNDAY_WEEK_START) % 7
    start = anchor - timedelta(days=days_since_sunday)
    return start, start + timedelta(days=6)


def metadata_for_package_name(package_name: str, source_label: str = "") -> WeekMetadata:
    if package_name in KNOWN_WEEK_METADATA:
        start, end, collection_label, run_anchor = KNOWN_WEEK_METADATA[package_name]
        return WeekMetadata(
            package_name=package_name,
            period_start=_parse_date(start),
            period_end=_parse_date(end),
            collection_label=collection_label,
            run_anchor=run_anchor,
        )

    match = re.search(r"(\d{4}-\d{2}-\d{2})", package_name)
    if match:
        anchor_date = _parse_date(match.group(1))
        start_date, end_date = calendar_week_bounds(anchor_date)
        collection_label = source_label or match.group(1)
        return WeekMetadata(
            package_name=package_name,
            period_start=start_date,
            period_end=end_date,
            collection_label=collection_label,
            run_anchor=anchor_date.isoformat(),
        )

    return WeekMetadata(
        package_name=package_name,
        period_start=date.min,
        period_end=date.min,
        collection_label=source_label or Path(package_name).name,
        run_anchor="",
    )


def sort_key_for_package(package: object) -> tuple[date, str]:
    week = getattr(package, "week", None)
    if week is None:
        return (date.min, getattr(package, "name", ""))
    return (week.period_start, getattr(package, "name", ""))
