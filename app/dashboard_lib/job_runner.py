from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.dashboard_lib.access_mode import require_write_enabled
from app.dashboard_lib.package_loader import PROJECT_ROOT
from app.dashboard_lib.pipeline_runner import CommandSpec


JOB_ROOT = PROJECT_ROOT / "outputs" / "dashboard_jobs"
RUNNING_STATUSES = {"queued", "running"}
TERMINAL_STATUSES = {"succeeded", "failed", "cancelled", "stale"}
STALE_GRACE_SECONDS = 10.0


@dataclass(frozen=True)
class DashboardJob:
    job_id: str
    status_path: Path
    log_path: Path


WRAPPER_CODE = r"""
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

status_path = Path(sys.argv[1])
log_path = Path(sys.argv[2])
command = json.loads(sys.argv[3])
cwd = sys.argv[4]

def now():
    return datetime.now(timezone.utc).isoformat()

def write_status(status, progress, message, returncode=None, **extra):
    payload = json.loads(status_path.read_text(encoding="utf-8"))
    payload.update({
        "status": status,
        "progress": progress,
        "message": message,
        "updated_at": now(),
    })
    if returncode is not None:
        payload["returncode"] = returncode
    payload.update(extra)
    status_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

write_status("running", 0.2, "Command started.")
with log_path.open("a", encoding="utf-8", errors="replace") as log:
    log.write(f"[{now()}] Command started\n")
    log.write(" ".join(command) + "\n")
    log.flush()
    process = subprocess.Popen(
        command,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    write_status("running", 0.25, "Command running.", child_pid=process.pid)
    for line in process.stdout or []:
        log.write(line)
        log.flush()
    returncode = process.wait()
    if returncode == 0:
        log.write(f"[{now()}] Command completed successfully\n")
        write_status("succeeded", 1.0, "Command completed successfully.", returncode)
    else:
        log.write(f"[{now()}] Command failed with return code {returncode}\n")
        write_status("failed", 1.0, f"Command failed with return code {returncode}.", returncode)
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_datetime(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value))
    except Exception:
        return None


def _process_alive(pid: Any) -> bool:
    try:
        value = int(pid)
    except Exception:
        return False
    if value <= 0:
        return False
    if os.name == "nt":
        try:
            completed = subprocess.run(
                ["tasklist", "/FI", f"PID eq {value}", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                check=False,
            )
            output = (completed.stdout or "") + (completed.stderr or "")
            return str(value) in output and "No tasks" not in output
        except Exception:
            return True
    try:
        os.kill(value, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except Exception:
        return False


def _mark_status(
    status_path: Path,
    payload: dict[str, Any],
    *,
    status: str,
    progress: float,
    message: str,
    returncode: int | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload.update(
        {
            "status": status,
            "progress": progress,
            "message": message,
            "updated_at": _now(),
        }
    )
    if returncode is not None:
        payload["returncode"] = returncode
    if extra:
        payload.update(extra)
    status_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def _append_log(log_path: Path, message: str) -> None:
    with log_path.open("a", encoding="utf-8", errors="replace") as log:
        log.write(f"[{_now()}] {message}\n")


def _refresh_stale_job(payload: dict[str, Any], status_path: Path) -> dict[str, Any]:
    status = str(payload.get("status") or "")
    if status not in RUNNING_STATUSES:
        return payload
    updated_at = _parse_datetime(payload.get("updated_at"))
    recently_updated = bool(updated_at and time.time() - updated_at.timestamp() < STALE_GRACE_SECONDS)
    pid = payload.get("pid")
    child_pid = payload.get("child_pid")
    has_live_process = _process_alive(pid) or _process_alive(child_pid)
    if has_live_process or recently_updated:
        return payload
    log_path = status_path.with_suffix(".log")
    _append_log(log_path, "Marked stale because the recorded background process is no longer running")
    return _mark_status(
        status_path,
        payload,
        status="stale",
        progress=1.0,
        message="Marked stale because the recorded background process is no longer running.",
    )


def running_jobs(job_root: Path = JOB_ROOT) -> list[dict[str, Any]]:
    return [job for job in list_jobs(job_root) if str(job.get("status") or "") in RUNNING_STATUSES]


def active_job(job_root: Path = JOB_ROOT) -> dict[str, Any] | None:
    jobs = running_jobs(job_root)
    return jobs[0] if jobs else None


def _descendant_pids(pid: int) -> list[int]:
    if os.name == "nt":
        return []
    try:
        completed = subprocess.run(
            ["pgrep", "-P", str(pid)],
            capture_output=True,
            text=True,
            check=False,
        )
    except Exception:
        return []
    children: list[int] = []
    for line in (completed.stdout or "").splitlines():
        try:
            child = int(line.strip())
        except ValueError:
            continue
        children.append(child)
        children.extend(_descendant_pids(child))
    return children


def _terminate_pid(pid: int, *, force: bool = False) -> None:
    if pid <= 0:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            text=True,
            check=False,
        )
        return
    sig = signal.SIGKILL if force else signal.SIGTERM
    try:
        os.kill(pid, sig)
    except ProcessLookupError:
        pass
    except PermissionError:
        pass


def _terminate_process_group(process_group_pid: int) -> None:
    if os.name == "nt":
        _terminate_pid(process_group_pid, force=True)
        return
    try:
        os.killpg(process_group_pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    except PermissionError:
        return
    time.sleep(1.0)
    try:
        os.killpg(process_group_pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except PermissionError:
        pass


def _terminate_job_processes(payload: dict[str, Any]) -> None:
    process_group_pid = payload.get("process_group_pid")
    if process_group_pid:
        try:
            _terminate_process_group(int(process_group_pid))
            return
        except Exception:
            pass
    pids: list[int] = []
    for key in ("child_pid", "pid"):
        try:
            pid = int(payload.get(key) or 0)
        except Exception:
            continue
        if pid > 0:
            pids.extend(_descendant_pids(pid))
            pids.append(pid)
    for pid in reversed(list(dict.fromkeys(pids))):
        _terminate_pid(pid)
    time.sleep(1.0)
    for pid in reversed(list(dict.fromkeys(pids))):
        if _process_alive(pid):
            _terminate_pid(pid, force=True)


def ensure_job_root(root: Path = JOB_ROOT) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    return root


def start_dashboard_job(
    spec: CommandSpec,
    *,
    job_root: Path = JOB_ROOT,
    allow_live: bool = False,
    env_overrides: dict[str, str] | None = None,
) -> DashboardJob:
    require_write_enabled("Starting dashboard jobs")
    existing = active_job(job_root)
    if existing is not None:
        raise RuntimeError(
            "A dashboard job is already running. Cancel or wait for the current job "
            f"before starting another one: {existing.get('job_id')}"
        )
    if not spec.executable:
        raise ValueError(spec.disabled_reason or "Command is disabled.")
    if "--run-live" in spec.command and not allow_live:
        raise ValueError("Live provider runs require explicit readiness confirmation.")
    clean_env_overrides = {
        str(key): str(value)
        for key, value in (env_overrides or {}).items()
        if str(key).strip() and str(value).strip()
    }

    root = ensure_job_root(job_root)
    job_id = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
    status_path = root / f"{job_id}.json"
    log_path = root / f"{job_id}.log"
    payload = {
        "job_id": job_id,
        "label": spec.label,
        "command": list(spec.command),
        "status": "queued",
        "progress": 0.0,
        "message": "Queued.",
        "created_at": _now(),
        "updated_at": _now(),
        "pid": None,
        "child_pid": None,
        "process_group_pid": None,
        "env_override_keys": sorted(clean_env_overrides),
    }
    status_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    log_path.write_text(f"[{_now()}] Queued dashboard job\n", encoding="utf-8")

    child_env = os.environ.copy()
    child_env.update(clean_env_overrides)
    popen_kwargs: dict[str, Any] = {
        "cwd": PROJECT_ROOT,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": os.name != "nt",
        "env": child_env,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        popen_kwargs["start_new_session"] = True
    process = subprocess.Popen(
        [
            sys.executable,
            "-c",
            WRAPPER_CODE,
            str(status_path),
            str(log_path),
            json.dumps(list(spec.command)),
            str(PROJECT_ROOT),
        ],
        **popen_kwargs,
    )
    payload["pid"] = process.pid
    payload["process_group_pid"] = process.pid
    payload["status"] = "running"
    payload["progress"] = 0.1
    payload["message"] = "Background process started."
    payload["updated_at"] = _now()
    status_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return DashboardJob(job_id=job_id, status_path=status_path, log_path=log_path)


def list_jobs(job_root: Path = JOB_ROOT) -> list[dict[str, Any]]:
    root = ensure_job_root(job_root)
    jobs: list[dict[str, Any]] = []
    for path in sorted(root.glob("*.json"), reverse=True):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            jobs.append(_refresh_stale_job(payload, path))
        except Exception:
            continue
    return jobs


def cancel_dashboard_job(job_id: str, job_root: Path = JOB_ROOT) -> dict[str, Any]:
    require_write_enabled("Cancelling dashboard jobs")
    root = ensure_job_root(job_root)
    status_path = root / f"{job_id}.json"
    if not status_path.exists():
        raise FileNotFoundError(status_path)
    payload = json.loads(status_path.read_text(encoding="utf-8"))
    status = str(payload.get("status") or "")
    if status not in RUNNING_STATUSES:
        return payload
    log_path = root / f"{job_id}.log"
    _append_log(log_path, "Cancellation requested from dashboard")
    _terminate_job_processes(payload)
    _append_log(log_path, "Dashboard cancellation completed")
    return _mark_status(
        status_path,
        payload,
        status="cancelled",
        progress=1.0,
        message="Cancelled from dashboard.",
        returncode=-15,
        extra={"cancelled_at": _now()},
    )


def read_job(job_id: str, job_root: Path = JOB_ROOT) -> dict[str, Any]:
    path = ensure_job_root(job_root) / f"{job_id}.json"
    if not path.exists():
        raise FileNotFoundError(path)
    return json.loads(path.read_text(encoding="utf-8"))


def read_log(job_id: str, job_root: Path = JOB_ROOT, *, tail_chars: int = 12000) -> str:
    path = ensure_job_root(job_root) / f"{job_id}.log"
    if not path.exists():
        return ""
    text = path.read_text(encoding="utf-8", errors="replace")
    root = str(PROJECT_ROOT.resolve())
    text = text.replace(root, ".").replace(root.replace("\\", "/"), ".")
    return text[-tail_chars:]


def elapsed_seconds(job: dict[str, Any]) -> float:
    created = job.get("created_at")
    if not created:
        return 0.0
    try:
        created_at = datetime.fromisoformat(str(created))
        return max(0.0, time.time() - created_at.timestamp())
    except Exception:
        return 0.0
