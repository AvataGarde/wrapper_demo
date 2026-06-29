from pathlib import Path

from scripts.import_raw_runs_to_db import discover_response_paths


def test_discover_response_paths_skips_non_response_json(tmp_path: Path):
    outputs = tmp_path / "outputs"
    date_dir = outputs / "2026-06-24"
    date_dir.mkdir(parents=True)
    response = date_dir / "topic-neutral__openai__attempt1.json"
    response.write_text("{}", encoding="utf-8")
    (date_dir / "three_week_metrics_summary.json").write_text("[]", encoding="utf-8")

    assert discover_response_paths(outputs_dir=outputs, dates=["2026-06-24"]) == [response]


def test_discover_response_paths_can_filter_provider(tmp_path: Path):
    outputs = tmp_path / "outputs"
    date_dir = outputs / "2026-06-24"
    date_dir.mkdir(parents=True)
    openai = date_dir / "topic-neutral__openai__attempt1.json"
    gemini = date_dir / "topic-neutral__gemini__attempt1.json"
    openai.write_text("{}", encoding="utf-8")
    gemini.write_text("{}", encoding="utf-8")

    assert discover_response_paths(outputs_dir=outputs, dates=["2026-06-24"], provider="openai") == [openai]
