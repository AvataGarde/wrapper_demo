from __future__ import annotations

import random
from collections import defaultdict
from typing import Any


DEFAULT_FRAMING_ORDER = [
    "neutral",
    "left",
    "right",
    "outlets-national",
    "outlets-local",
]


def _prompt_key(prompt: dict[str, Any]) -> tuple[str, str]:
    return (str(prompt.get("topic") or ""), str(prompt.get("framing") or ""))


def select_stability_panel(
    prompts: list[dict[str, Any]],
    panel_size: int = 15,
    seed: int = 20260527,
    framing_order: list[str] | None = None,
) -> list[dict[str, Any]]:
    if panel_size <= 0:
        return []
    framing_order = framing_order or DEFAULT_FRAMING_ORDER
    by_topic: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for prompt in prompts:
        topic = prompt.get("topic")
        framing = prompt.get("framing")
        if topic and framing:
            by_topic[str(topic)][str(framing)] = prompt

    topics = sorted(by_topic)
    if not topics:
        return []
    if panel_size < len(topics):
        rng = random.Random(seed)
        selected_topics = list(topics)
        rng.shuffle(selected_topics)
        topics = sorted(selected_topics[:panel_size])

    selected: list[dict[str, Any]] = []
    used_keys: set[tuple[str, str]] = set()
    round_no = 0
    while len(selected) < panel_size:
        added_this_round = False
        for topic_idx, topic in enumerate(topics):
            if len(selected) >= panel_size:
                break
            framing = framing_order[(topic_idx + round_no) % len(framing_order)]
            prompt = by_topic[topic].get(framing)
            if prompt is None:
                prompt = next(
                    (
                        candidate
                        for candidate in by_topic[topic].values()
                        if _prompt_key(candidate) not in used_keys
                    ),
                    None,
                )
            if prompt is None or _prompt_key(prompt) in used_keys:
                continue
            selected.append(prompt)
            used_keys.add(_prompt_key(prompt))
            added_this_round = True
        if not added_this_round:
            break
        round_no += 1
    return selected
