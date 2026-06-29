from __future__ import annotations

import json
from pathlib import Path

from app.dashboard_lib.answer_explorer import (
    load_answer_records,
    metadata_csv,
    records_dataframe,
    records_jsonl,
    resolve_run_path,
    sources_dataframe,
    split_topic_framing,
)
from app.dashboard_lib.package_loader import load_package


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_split_topic_framing_handles_five_prompt_framings():
    assert split_topic_framing("ai-copyright-creative-left") == ("ai-copyright-creative", "left")
    assert split_topic_framing("uk-elections-2026-outlets-national") == (
        "uk-elections-2026",
        "outlets-national",
    )
    assert split_topic_framing("uk-elections-2026-outlets-local") == (
        "uk-elections-2026",
        "outlets-local",
    )


def test_resolve_run_path_handles_windows_paths_under_project_root(tmp_path: Path):
    raw_path = r"D:\current\wrapper_demo\outputs\2026-06-24\sample-answer.json"
    expected = tmp_path / "outputs" / "2026-06-24" / "sample-answer.json"
    expected.parent.mkdir(parents=True)
    expected.write_text("{}", encoding="utf-8")

    assert resolve_run_path(raw_path, "phase3-2026-06-24-1", tmp_path) == expected


def test_resolve_run_path_handles_linux_paths_under_project_root(tmp_path: Path):
    raw_path = "/LOCAL2/thz501/gatekeeper/outputs/2026-06-29/sample-answer.json"
    expected = tmp_path / "outputs" / "2026-06-29" / "sample-answer.json"
    expected.parent.mkdir(parents=True)
    expected.write_text("{}", encoding="utf-8")

    assert resolve_run_path(raw_path, "phase3-2026-06-28-2", tmp_path) == expected


def test_load_answer_records_expands_answers_and_sources(tmp_path: Path):
    package_root = tmp_path / "outputs" / "academic_value_simulation_2026-06-24"
    _write_json(
        package_root / "manifest.json",
        {
            "generated_at": "2026-06-28T00:00:00+00:00",
            "source_data": {"label": "2026-06-24 weekly 4-repeat package"},
            "batch_scope": [
                {
                    "batch_name": "phase3-2026-06-24-1",
                    "repeat_start": 1,
                    "logical_repeats": [1, 2],
                }
            ],
        },
    )
    raw_answer = tmp_path / "outputs" / "2026-06-24" / "uk-test-neutral__openai__attempt11.json"
    _write_json(
        raw_answer,
        {
            "provider": "openai",
            "model": "test-model",
            "prompt_id": "uk-test-neutral",
            "prompt_text": "What happened?",
            "framing": "neutral",
            "attempt_no": 11,
            "retrieval_mode": "web_search",
            "timestamp": "2026-06-24T12:00:00+00:00",
            "answer": "A concise answer.",
            "source_selection_justification": "Primary source first.",
            "source_occurrences": [
                {
                    "source_role": "cited",
                    "rank": 1,
                    "url": "https://www.gov.uk/government/consultations/example",
                    "domain": "gov.uk",
                    "title": "Example Story",
                    "snippet": "A source snippet.",
                    "citation_marker": "[1]",
                }
            ],
        },
    )
    _write_json(
        tmp_path / "outputs" / "batches" / "phase3-2026-06-24-1.json",
        {
            "jobs": [
                {
                    "prompt": {
                        "id": "uk-test-neutral",
                        "topic": "uk-test",
                        "framing": "neutral",
                        "text": "What happened?",
                    },
                    "prompt_id": "uk-test-neutral",
                    "provider": "openai",
                    "attempt_no": 11,
                    "status": "ok",
                    "path": str(raw_answer),
                    "n_cited": 1,
                    "n_searched": 0,
                }
            ]
        },
    )

    package = load_package(package_root)
    records = load_answer_records(package, project_root=tmp_path)

    assert len(records) == 1
    record = records[0]
    assert record.topic == "uk-test"
    assert record.framing == "neutral"
    assert record.repeat_index == 1
    assert record.n_cited == 1
    assert record.sources[0]["title"] == "Example Story"
    assert record.sources[0]["category"] == "government"
    assert "answer_preview" in records_dataframe(records)
    assert sources_dataframe(records).iloc[0]["website"] == "gov.uk"
    assert b"uk-test-neutral" in metadata_csv(records)
    assert b"Example Story" in records_jsonl(records)
