from __future__ import annotations

import sys
import time
import json

from app.dashboard_lib.job_runner import active_job, cancel_dashboard_job, list_jobs, read_log, start_dashboard_job
from app.dashboard_lib.pipeline_runner import CommandSpec


def test_dashboard_job_runner_writes_status_and_log(tmp_path):
    spec = CommandSpec(
        label="test job",
        command=(sys.executable, "-c", "print('dashboard job ok')"),
        executable=True,
    )

    job = start_dashboard_job(spec, job_root=tmp_path)
    for _ in range(40):
        jobs = list_jobs(tmp_path)
        if jobs and jobs[0].get("status") == "succeeded":
            break
        time.sleep(0.1)

    jobs = list_jobs(tmp_path)
    log = read_log(job.job_id, tmp_path)

    assert jobs[0]["status"] == "succeeded"
    assert "dashboard job ok" in log


def test_dashboard_job_runner_blocks_concurrent_jobs(tmp_path):
    slow = CommandSpec(
        label="slow job",
        command=(sys.executable, "-c", "import time; time.sleep(30)"),
        executable=True,
    )
    second = CommandSpec(
        label="second job",
        command=(sys.executable, "-c", "print('second')"),
        executable=True,
    )

    job = start_dashboard_job(slow, job_root=tmp_path)
    try:
        for _ in range(40):
            if active_job(tmp_path) is not None:
                break
            time.sleep(0.1)

        try:
            start_dashboard_job(second, job_root=tmp_path)
        except RuntimeError as exc:
            assert "already running" in str(exc)
        else:
            raise AssertionError("concurrent dashboard job unexpectedly started")
    finally:
        cancel_dashboard_job(job.job_id, tmp_path)


def test_cancel_dashboard_job_marks_running_job_cancelled(tmp_path):
    spec = CommandSpec(
        label="cancel job",
        command=(sys.executable, "-c", "import time; time.sleep(30)"),
        executable=True,
    )

    job = start_dashboard_job(spec, job_root=tmp_path)
    for _ in range(40):
        payload = active_job(tmp_path)
        if payload is not None:
            break
        time.sleep(0.1)

    cancelled = cancel_dashboard_job(job.job_id, tmp_path)
    log = read_log(job.job_id, tmp_path)

    assert cancelled["status"] == "cancelled"
    assert cancelled["returncode"] == -15
    assert active_job(tmp_path) is None
    assert "Cancellation requested from dashboard" in log


def test_dashboard_job_runner_blocks_live_without_confirmation(tmp_path):
    spec = CommandSpec(
        label="live",
        command=(sys.executable, "-c", "print('no')", "--run-live"),
        executable=True,
        requires_live_confirmation=True,
    )

    try:
        start_dashboard_job(spec, job_root=tmp_path)
    except ValueError as exc:
        assert "confirmation" in str(exc)
    else:
        raise AssertionError("live job started without confirmation")


def test_dashboard_job_runner_passes_env_overrides_without_persisting_secret(tmp_path):
    spec = CommandSpec(
        label="env job",
        command=(
            sys.executable,
            "-c",
            "import os; print('env ok' if os.environ.get('DASHBOARD_TEST_KEY') else 'missing')",
        ),
        executable=True,
    )

    job = start_dashboard_job(
        spec,
        job_root=tmp_path,
        env_overrides={"DASHBOARD_TEST_KEY": "secret-value-not-for-logs"},
    )
    for _ in range(40):
        jobs = list_jobs(tmp_path)
        if jobs and jobs[0].get("status") == "succeeded":
            break
        time.sleep(0.1)

    payload = json.loads(job.status_path.read_text(encoding="utf-8"))
    log = read_log(job.job_id, tmp_path)

    assert "env ok" in log
    assert payload["env_override_keys"] == ["DASHBOARD_TEST_KEY"]
    assert "secret-value-not-for-logs" not in log
    assert "secret-value-not-for-logs" not in job.status_path.read_text(encoding="utf-8")
