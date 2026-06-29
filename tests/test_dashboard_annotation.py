from __future__ import annotations

from datetime import datetime

import pandas as pd
import yaml

from app.dashboard_lib.annotation import apply_domain_updates, validate_annotation_dataframe


def test_annotation_validation_and_apply(tmp_path):
    registry = tmp_path / "domains.yaml"
    registry.write_text(
        yaml.safe_dump(
            {
                "categories": {"academic": {"description": "Academic"}},
                "suffix_rules": [],
                "internal_sources": {},
                "domains": {},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    upload = pd.DataFrame(
        [
            {
                "domain": "www.example.edu",
                "collaborator_category": "academic",
                "collaborator_publisher": "Example University",
                "collaborator_notes": "Reviewed",
            }
        ]
    )

    validation = validate_annotation_dataframe(upload)
    backup = apply_domain_updates(
        validation.proposed_changes,
        registry_path=registry,
        timestamp=datetime(2026, 6, 27, 12, 0, 0),
    )

    updated = yaml.safe_load(registry.read_text(encoding="utf-8"))
    assert validation.valid is True
    assert validation.actionable_rows == 1
    assert backup.exists()
    assert updated["domains"]["example.edu"]["category"] == "academic"
    assert updated["domains"]["example.edu"]["publisher"] == "Example University"
    assert updated["domains"]["example.edu"]["confidence"] == "collaborator_reviewed"


def test_annotation_validation_requires_domain_and_action_columns():
    validation = validate_annotation_dataframe(pd.DataFrame([{"url": "https://example.org"}]))

    assert validation.valid is False
    assert any("domain" in error for error in validation.errors)
    assert any("action column" in error for error in validation.errors)
