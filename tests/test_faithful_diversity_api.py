import json
import threading
from pathlib import Path
from urllib.request import Request, urlopen

from scripts.serve_faithful_diversity_api import (
    FaithfulDiversityHTTPServer,
    FaithfulDiversityRequestHandler,
)


def test_faithful_diversity_api_serves_manifest_and_chart(tmp_path):
    root = tmp_path / "metrics"
    chart = root / "charts" / "analysis" / "example.png"
    chart.parent.mkdir(parents=True)
    chart.write_bytes(b"fake-png-bytes")
    manifest = {
        "schema_version": 1,
        "charts": [{
            "id": "analysis.example",
            "relative_path": "charts/analysis/example.png",
            "artifact_url": "/api/faithful-diversity/artifacts/charts/analysis/example.png",
        }],
    }
    (root / "faithful_diversity_artifact_manifest.json").write_text(
        json.dumps(manifest),
        encoding="utf-8",
    )
    server, base_url, thread = start_server(root)
    try:
        health = read_json(f"{base_url}/health")
        assert health["ok"] is True
        served_manifest = read_json(f"{base_url}/api/faithful-diversity/manifest")
        assert served_manifest["charts"][0]["id"] == "analysis.example"
        with urlopen(f"{base_url}/api/faithful-diversity/charts/analysis.example", timeout=10) as response:
            assert response.status == 200
            assert response.read() == b"fake-png-bytes"
    finally:
        stop_server(server, thread)


def test_faithful_diversity_api_generate_endpoint_calls_generator(tmp_path, monkeypatch):
    root = tmp_path / "metrics"
    root.mkdir()
    called = {}

    def fake_generate_integrated_report(**kwargs):
        called.update(kwargs)
        return {
            "report": str(root / "reports" / "faithful_diversity_integrated_analysis.md"),
            "manifest": str(root / "faithful_diversity_artifact_manifest.json"),
            "counts": {"charts": 0},
        }

    monkeypatch.setattr(
        "scripts.serve_faithful_diversity_api.generate_integrated_report",
        fake_generate_integrated_report,
    )
    server, base_url, thread = start_server(root)
    try:
        request = Request(
            f"{base_url}/api/faithful-diversity/generate",
            data=json.dumps({"skip_extended": True, "bootstrap_samples": 7}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=10) as response:
            payload = json.loads(response.read().decode("utf-8"))
        assert payload["ok"] is True
        assert called["input_dir"] == root.resolve()
        assert called["skip_extended"] is True
        assert called["bootstrap_samples"] == 7
    finally:
        stop_server(server, thread)


def start_server(root: Path):
    server = FaithfulDiversityHTTPServer(
        ("127.0.0.1", 0),
        FaithfulDiversityRequestHandler,
        input_dir=root,
        cited_path=root / "cited.jsonl",
        searched_path=root / "searched.jsonl",
        bootstrap_samples=10,
        seed=123,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    return server, f"http://{host}:{port}", thread


def stop_server(server, thread):
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def read_json(url: str):
    with urlopen(url, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))
