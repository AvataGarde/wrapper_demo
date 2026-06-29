import json, shutil
from pathlib import Path

p = Path("outputs/batches/phase3-2026-06-15.json")
backup = p.with_suffix(".before-gemini-quota-rescue.json")
shutil.copy2(p, backup)

m = json.loads(p.read_text(encoding="utf-8"))
reset = 0

for j in m["jobs"]:
    errors = " ".join(j.get("errors") or [])
    if (
        j.get("provider") == "gemini"
        and j.get("status") == "failed"
        and ("RESOURCE_EXHAUSTED" in errors or "quota" in errors.lower())
    ):
        j["status"] = "pending"
        j["errors"] = []
        j["run_id"] = None
        # Keep attempt_no unchanged; path can be overwritten by the successful retry.
        j["path"] = None
        reset += 1

m["ended_at"] = None
p.write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")

print(f"backup={backup}")
print(f"reset={reset}")