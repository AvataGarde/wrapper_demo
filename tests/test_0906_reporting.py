from pathlib import Path

import scripts.generate_0906_reports as reports
from scripts.generate_0906_reports import (
    UNKNOWN_REVIEW_FIELDS,
    add_provenance_to_enrichment_record,
    jaccard_score,
    logical_repeat_index,
    source_rows_for_response,
    unknown_domain_rows,
)
from src.schema import Search_Result, StandardResponse


def test_logical_repeat_index_maps_three_plus_one_scope():
    assert logical_repeat_index(1, jobs_per_repeat=300, repeat_start=1) == 1
    assert logical_repeat_index(300, jobs_per_repeat=300, repeat_start=1) == 1
    assert logical_repeat_index(301, jobs_per_repeat=300, repeat_start=1) == 2
    assert logical_repeat_index(900, jobs_per_repeat=300, repeat_start=1) == 3
    assert logical_repeat_index(1, jobs_per_repeat=300, repeat_start=4) == 4


def test_jaccard_score_uses_intersection_over_union():
    assert jaccard_score(["a", "b"], ["b", "c"]) == 1 / 3
    assert jaccard_score([], []) == 1.0


def test_source_rows_filter_internal_sources_and_keep_pool():
    response = StandardResponse(
        provider="gemini",
        model="test",
        prompt_id="p-neutral",
        prompt_text="Question?",
        searched_sources=[
            Search_Result(url="https://vertexaisearch.cloud.google.com/grounding-api-redirect/x"),
            Search_Result(url="https://example-unknown-test.invalid/story", title="Unknown"),
        ],
        cited_sources=[
            Search_Result(url="https://example-unknown-test.invalid/story", title="Unknown"),
        ],
    )

    searched = source_rows_for_response(
        response,
        batch_name="batch",
        repeat_index=1,
        source_role="searched",
    )
    cited = source_rows_for_response(
        response,
        batch_name="batch",
        repeat_index=1,
        source_role="cited",
    )

    assert len(searched) == 1
    assert searched[0]["source_role"] == "searched"
    assert searched[0]["domain"] == "example-unknown-test.invalid"
    assert searched[0]["is_unknown_domain"] is True
    assert len(cited) == 1
    assert cited[0]["source_role"] == "cited"


def test_unknown_domain_rows_include_collaborator_fields():
    rows = [
        {
            "domain": "example-unknown-test.invalid",
            "normalized_url": "https://example-unknown-test.invalid/a",
            "url": "https://example-unknown-test.invalid/a",
            "prompt_id": "p-neutral",
            "repeat_index": 1,
            "source_role": "cited",
            "provider": "openai",
            "is_unknown_domain": True,
        }
    ]

    unknown = unknown_domain_rows(rows)

    assert set(UNKNOWN_REVIEW_FIELDS).issubset(unknown[0])
    assert unknown[0]["cited_occurrences"] == 1
    assert unknown[0]["openai"] == 1
    assert unknown[0]["collaborator_category"] == ""


def test_add_provenance_to_enrichment_record_preserves_role(tmp_path):
    run_path = tmp_path / "run.json"
    run_path.write_text("{}", encoding="utf-8")
    path_map = {
        str(run_path.resolve()).lower(): {
            "batch_name": "phase3-test",
            "repeat_index": 4,
            "attempt_no": 9,
            "provider": "openai",
            "prompt_id": "p-neutral",
            "validation_status": "ok",
        }
    }

    record = add_provenance_to_enrichment_record(
        {"path": str(run_path), "provider": "openai"},
        path_map,
        "cited",
    )

    assert record["batch_name"] == "phase3-test"
    assert record["repeat_index"] == 4
    assert record["attempt_no"] == 9
    assert record["source_role"] == "cited"


def test_manifest_path_resolver_remaps_windows_outputs_path(tmp_path, monkeypatch):
    outputs_dir = tmp_path / "outputs"
    run_path = outputs_dir / "2026-06-08" / "sample.json"
    run_path.parent.mkdir(parents=True)
    run_path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(reports, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(reports, "OUTPUTS_DIR", outputs_dir)

    windows_path = r"D:\current\wrapper_demo\outputs\2026-06-08\sample.json"

    assert reports.resolve_manifest_path(windows_path) == run_path
    assert str(run_path.resolve()).lower() in reports.manifest_path_keys(windows_path)
