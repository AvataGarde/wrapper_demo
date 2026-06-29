from __future__ import annotations

import hashlib
import hmac
import os


READ_ONLY_ENV = "LLM_AUDIT_DASHBOARD_READ_ONLY"
ADMIN_PASSWORD_ENV = "LLM_AUDIT_DASHBOARD_ADMIN_PASSWORD"
ADMIN_PASSWORD_HASH_ENV = "LLM_AUDIT_DASHBOARD_ADMIN_PASSWORD_SHA256"
EDITOR_UNLOCK_SESSION_KEY = "llm_audit_editor_unlocked"
TRUE_VALUES = {"1", "true", "yes", "on", "read-only", "readonly", "viewer"}


def read_only_process_enabled() -> bool:
    value = os.environ.get(READ_ONLY_ENV, "")
    return value.strip().lower() in TRUE_VALUES


def admin_password_configured() -> bool:
    return bool(os.environ.get(ADMIN_PASSWORD_HASH_ENV, "").strip() or os.environ.get(ADMIN_PASSWORD_ENV, "").strip())


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def verify_admin_password(candidate: str) -> bool:
    candidate = candidate or ""
    if not candidate:
        return False
    expected_hash = os.environ.get(ADMIN_PASSWORD_HASH_ENV, "").strip().lower()
    if expected_hash:
        return hmac.compare_digest(_sha256(candidate), expected_hash)
    expected_plaintext = os.environ.get(ADMIN_PASSWORD_ENV, "")
    return bool(expected_plaintext) and hmac.compare_digest(candidate, expected_plaintext)


def session_editor_unlocked() -> bool:
    try:
        import streamlit as st

        return bool(st.session_state.get(EDITOR_UNLOCK_SESSION_KEY, False))
    except Exception:
        return False


def set_session_editor_unlocked(value: bool) -> None:
    import streamlit as st

    st.session_state[EDITOR_UNLOCK_SESSION_KEY] = bool(value)


def dashboard_read_only() -> bool:
    return read_only_process_enabled() and not session_editor_unlocked()


def read_only_message(action: str = "This action") -> str:
    return (
        f"{action} is disabled because this dashboard process is running in read-only "
        f"viewer mode ({READ_ONLY_ENV}=1). Admin unlock is required to enable editor "
        "controls for this browser session."
    )


def require_write_enabled(action: str = "This action") -> None:
    if dashboard_read_only():
        raise PermissionError(read_only_message(action))
