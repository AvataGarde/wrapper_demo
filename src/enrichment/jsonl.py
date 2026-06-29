from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable


def dumps_jsonl(record: dict) -> str:
    return json.dumps(record, ensure_ascii=True, separators=(",", ":"), default=str)


def iter_jsonl(path: Path) -> Iterable[dict]:
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)
