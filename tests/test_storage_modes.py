from src import storage
from src.schema import StandardResponse


def test_db_mode_uses_enable_db_save_env(monkeypatch):
    monkeypatch.setenv("ENABLE_DB_SAVE", "file")

    assert storage._db_mode_enabled() is False


def test_db_mode_requires_database_configuration(monkeypatch):
    monkeypatch.setenv("ENABLE_DB_SAVE", "both")
    for key in ["DATABASE_URL", "PGHOST", "PGPORT", "PGUSER", "PGPASSWORD", "PGDATABASE"]:
        monkeypatch.delenv(key, raising=False)

    assert storage._db_mode_enabled() is False


def test_storage_sql_uses_cited_sources_not_old_citations_table():
    source = open("src/storage.py", encoding="utf-8").read()

    assert "INSERT INTO cited_sources" in source
    assert "INSERT INTO citations" not in source
    assert 'DB_ENABLED_ENV = "ENABLE_DB_SAVE"' in source


def test_export_excel_strips_illegal_control_characters(tmp_path):
    run_path = tmp_path / "run.json"
    response = StandardResponse(
        provider="openai",
        model="test",
        prompt_id="p-neutral",
        prompt_text="Question?",
        answer="Good text\x0bwith hidden control character",
    )
    run_path.write_text(response.model_dump_json(), encoding="utf-8")
    out_path = tmp_path / "audit.xlsx"

    storage.export_excel(paths=[str(run_path)], out_path=str(out_path))

    assert out_path.exists()


def test_postgres_safe_strips_nul_bytes_recursively():
    value = {
        "answer": "Good\x00 text",
        "sources": [
            {"title": "Title\x00", "raw_json": {"snippet": "A\x00B"}},
        ],
        "untouched": 3,
    }

    assert storage._postgres_safe(value) == {
        "answer": "Good text",
        "sources": [
            {"title": "Title", "raw_json": {"snippet": "AB"}},
        ],
        "untouched": 3,
    }
