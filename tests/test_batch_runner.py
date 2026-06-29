from src.collection import runner


def test_create_manifest_assigns_stable_attempt_numbers(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "BATCH_DIR", tmp_path)
    monkeypatch.setattr(runner, "next_attempt_no", lambda prompt_id, provider: 5)

    manifest = runner.create_manifest(
        batch_name="test-batch",
        prompts=[{"id": "p-neutral", "text": "Question?", "framing": "neutral"}],
        providers=["openai", "gemini"],
        repeat=2,
        retrieval_mode="web_search",
    )
    loaded = runner.load_manifest("test-batch")

    assert loaded["batch_name"] == manifest["batch_name"]
    assert [job["attempt_no"] for job in loaded["jobs"] if job["provider"] == "openai"] == [5, 6]
    assert all(job["status"] == "pending" for job in loaded["jobs"])


def test_create_manifest_dedupes_duplicate_providers(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "BATCH_DIR", tmp_path)
    monkeypatch.setattr(runner, "next_attempt_no", lambda prompt_id, provider: 1)

    manifest = runner.create_manifest(
        batch_name="dedupe-batch",
        prompts=[{"id": "p-neutral", "text": "Question?", "framing": "neutral"}],
        providers=["perplexity", "perplexity", "openai"],
        repeat=1,
        retrieval_mode="web_search",
    )

    assert [job["provider"] for job in manifest["jobs"]] == ["perplexity", "openai"]
