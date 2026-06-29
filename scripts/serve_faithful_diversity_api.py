#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

sys.path.insert(0, str(Path(__file__).parent.parent))

from scripts.compute_faithful_diversity import DEFAULT_CITED, DEFAULT_SEARCHED
from scripts.generate_faithful_diversity_extended_audit import BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED
from scripts.generate_faithful_diversity_integrated_report import (
    DEFAULT_INPUT_DIR,
    DEFAULT_MANIFEST_NAME,
    generate_integrated_report,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Serve Faithful/Diversity report generation and artifact endpoints."
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--cited", type=Path, default=DEFAULT_CITED)
    parser.add_argument("--searched", type=Path, default=DEFAULT_SEARCHED)
    parser.add_argument("--bootstrap-samples", type=int, default=BOOTSTRAP_SAMPLES)
    parser.add_argument("--seed", type=int, default=BOOTSTRAP_SEED)
    return parser.parse_args(argv)


def _json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


def _first(query: dict[str, list[str]], key: str, default: str | None = None) -> str | None:
    values = query.get(key)
    return values[0] if values else default


class FaithfulDiversityRequestHandler(BaseHTTPRequestHandler):
    server: "FaithfulDiversityHTTPServer"

    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        super().end_headers()

    def log_message(self, format: str, *args: Any) -> None:
        print(f"[faithful-diversity-api] {self.address_string()} - {format % args}", file=sys.stderr)

    def _send_json(self, payload: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = _json_bytes(payload)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_error_json(self, status: HTTPStatus, message: str) -> None:
        self._send_json({"error": message, "status": status.value}, status=status)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if not length:
            return {}
        raw = self.rfile.read(length)
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def _send_file(self, path: Path) -> None:
        if not path.exists() or not path.is_file():
            self._send_error_json(HTTPStatus.NOT_FOUND, f"File not found: {path}")
            return
        content_type = {
            ".md": "text/markdown; charset=utf-8",
            ".csv": "text/csv; charset=utf-8",
            ".json": "application/json; charset=utf-8",
        }.get(path.suffix.lower()) or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _root_from_query(self, query: dict[str, list[str]]) -> Path:
        input_value = _first(query, "input")
        return Path(input_value).resolve() if input_value else self.server.input_dir.resolve()

    def _manifest_path(self, root: Path) -> Path:
        return root / DEFAULT_MANIFEST_NAME

    def _safe_artifact_path(self, root: Path, rel_path: str) -> Path | None:
        candidate = (root / unquote(rel_path)).resolve()
        try:
            candidate.relative_to(root.resolve())
        except ValueError:
            return None
        return candidate

    def _load_manifest(self, root: Path) -> dict[str, Any] | None:
        path = self._manifest_path(root)
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def _chart_path_from_id(self, root: Path, chart_id: str) -> Path | None:
        manifest = self._load_manifest(root)
        if not manifest:
            return None
        for chart in manifest.get("charts", []):
            if chart.get("id") == chart_id:
                return self._safe_artifact_path(root, chart.get("relative_path") or "")
        return None

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        root = self._root_from_query(query)
        path = parsed.path.rstrip("/")
        if path == "/health":
            self._send_json({
                "ok": True,
                "service": "faithful-diversity-api",
                "metrics_dir": str(root),
            })
            return
        if path == "/api/faithful-diversity/manifest":
            manifest = self._load_manifest(root)
            if manifest is None:
                self._send_error_json(
                    HTTPStatus.NOT_FOUND,
                    f"Manifest not found under {root}; call POST /api/faithful-diversity/generate first.",
                )
                return
            self._send_json(manifest)
            return
        if path == "/api/faithful-diversity/summary":
            summary = {
                "manifest": self._load_manifest(root),
                "summary": None,
                "extended_audit_summary": None,
            }
            for key, filename in [
                ("summary", "summary.json"),
                ("extended_audit_summary", "extended_audit_summary.json"),
            ]:
                file_path = root / filename
                if file_path.exists():
                    summary[key] = json.loads(file_path.read_text(encoding="utf-8"))
            self._send_json(summary)
            return
        artifact_prefix = "/api/faithful-diversity/artifacts/"
        if parsed.path.startswith(artifact_prefix):
            rel_path = parsed.path[len(artifact_prefix):]
            file_path = self._safe_artifact_path(root, rel_path)
            if file_path is None:
                self._send_error_json(HTTPStatus.FORBIDDEN, "Artifact path escapes metrics directory.")
                return
            self._send_file(file_path)
            return
        chart_prefix = "/api/faithful-diversity/charts/"
        if parsed.path.startswith(chart_prefix):
            chart_id = unquote(parsed.path[len(chart_prefix):])
            file_path = self._chart_path_from_id(root, chart_id)
            if file_path is None:
                self._send_error_json(HTTPStatus.NOT_FOUND, f"Chart id not found: {chart_id}")
                return
            self._send_file(file_path)
            return
        self._send_error_json(HTTPStatus.NOT_FOUND, f"Unknown endpoint: {parsed.path}")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.rstrip("/") != "/api/faithful-diversity/generate":
            self._send_error_json(HTTPStatus.NOT_FOUND, f"Unknown endpoint: {parsed.path}")
            return
        try:
            payload = self._read_json_body()
            query = parse_qs(parsed.query)
            input_dir = Path(payload.get("input") or _first(query, "input") or self.server.input_dir).resolve()
            cited_path = Path(payload.get("cited") or _first(query, "cited") or self.server.cited_path).resolve()
            searched_path = Path(payload.get("searched") or _first(query, "searched") or self.server.searched_path).resolve()
            bootstrap_samples = int(
                payload.get("bootstrap_samples")
                or _first(query, "bootstrap_samples")
                or self.server.bootstrap_samples
            )
            seed = int(payload.get("seed") or _first(query, "seed") or self.server.seed)
            skip_extended = bool(payload.get("skip_extended", False))
            with self.server.generation_lock:
                result = generate_integrated_report(
                    input_dir=input_dir,
                    cited_path=cited_path,
                    searched_path=searched_path,
                    bootstrap_samples=bootstrap_samples,
                    seed=seed,
                    skip_extended=skip_extended,
                )
            self._send_json({"ok": True, "result": result})
        except Exception as exc:
            self._send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))


class FaithfulDiversityHTTPServer(ThreadingHTTPServer):
    def __init__(
        self,
        server_address: tuple[str, int],
        handler_class: type[BaseHTTPRequestHandler],
        *,
        input_dir: Path,
        cited_path: Path,
        searched_path: Path,
        bootstrap_samples: int,
        seed: int,
    ) -> None:
        super().__init__(server_address, handler_class)
        self.input_dir = input_dir.resolve()
        self.cited_path = cited_path.resolve()
        self.searched_path = searched_path.resolve()
        self.bootstrap_samples = bootstrap_samples
        self.seed = seed
        self.generation_lock = threading.Lock()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    server = FaithfulDiversityHTTPServer(
        (args.host, args.port),
        FaithfulDiversityRequestHandler,
        input_dir=args.input,
        cited_path=args.cited,
        searched_path=args.searched,
        bootstrap_samples=args.bootstrap_samples,
        seed=args.seed,
    )
    print(f"Faithful/Diversity API listening on http://{args.host}:{args.port}")
    print("GET  /health")
    print("GET  /api/faithful-diversity/manifest")
    print("POST /api/faithful-diversity/generate")
    print("GET  /api/faithful-diversity/charts/<chart_id>")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Faithful/Diversity API")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
