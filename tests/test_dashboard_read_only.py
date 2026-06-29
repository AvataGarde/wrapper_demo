from __future__ import annotations

import hashlib
import sys

import pandas as pd

from app.dashboard_lib import access_mode
from app.dashboard_lib import ui
from app.dashboard_lib.access_mode import (
    ADMIN_PASSWORD_HASH_ENV,
    READ_ONLY_ENV,
    dashboard_read_only,
    read_only_message,
    verify_admin_password,
)
from app.dashboard_lib.annotation import apply_domain_updates
from app.dashboard_lib.job_runner import start_dashboard_job
from app.dashboard_lib.pipeline_runner import CommandSpec


def test_dashboard_read_only_env_flag(monkeypatch):
    monkeypatch.delenv(READ_ONLY_ENV, raising=False)
    assert dashboard_read_only() is False

    monkeypatch.setenv(READ_ONLY_ENV, "1")
    assert dashboard_read_only() is True
    assert "read-only viewer mode" in read_only_message("Applying changes")


def test_admin_password_hash_verification(monkeypatch):
    monkeypatch.setenv(ADMIN_PASSWORD_HASH_ENV, hashlib.sha256(b"secret").hexdigest())

    assert verify_admin_password("secret")
    assert not verify_admin_password("wrong")


def test_unlocked_session_overrides_read_only_process(monkeypatch):
    monkeypatch.setenv(READ_ONLY_ENV, "1")
    monkeypatch.setattr(access_mode, "session_editor_unlocked", lambda: True)

    assert dashboard_read_only() is False


def test_read_only_blocks_dashboard_jobs(monkeypatch, tmp_path):
    monkeypatch.setenv(READ_ONLY_ENV, "1")
    spec = CommandSpec(
        label="test job",
        command=(sys.executable, "-c", "print('should not run')"),
        executable=True,
    )

    try:
        start_dashboard_job(spec, job_root=tmp_path)
    except PermissionError as exc:
        assert "read-only" in str(exc)
    else:
        raise AssertionError("read-only dashboard started a job")


def test_read_only_blocks_domain_registry_writes(monkeypatch, tmp_path):
    monkeypatch.setenv(READ_ONLY_ENV, "1")
    registry = tmp_path / "domains.yaml"
    registry.write_text("domains: {}\n", encoding="utf-8")
    proposed = pd.DataFrame([{"domain": "example.org", "category": "academic"}])

    try:
        apply_domain_updates(proposed, registry_path=registry)
    except PermissionError as exc:
        assert "read-only" in str(exc)
    else:
        raise AssertionError("read-only dashboard wrote domains.yaml")


def test_read_only_plotly_config_removes_download_export(monkeypatch):
    monkeypatch.setattr(ui, "dashboard_read_only", lambda: True)

    config = ui.plotly_chart_config()

    assert "toImage" in config["modeBarButtonsToRemove"]
    assert "sendDataToCloud" in config["modeBarButtonsToRemove"]


def test_editor_plotly_config_keeps_chart_export_available(monkeypatch):
    monkeypatch.setattr(ui, "dashboard_read_only", lambda: False)

    config = ui.plotly_chart_config()

    assert "modeBarButtonsToRemove" not in config
