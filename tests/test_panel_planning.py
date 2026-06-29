from collections import Counter

from src.collection.panel import select_stability_panel
from src.prompts import load_prompts


def test_stability_panel_covers_all_topics_with_balanced_framings():
    panel = select_stability_panel(load_prompts(), panel_size=15, seed=20260527)

    topics = Counter(prompt["topic"] for prompt in panel)
    framings = Counter(prompt["framing"] for prompt in panel)

    assert len(panel) == 15
    assert set(topics.values()) == {1}
    assert set(framings.values()) == {3}


def test_stability_panel_is_deterministic_for_seed():
    first = select_stability_panel(load_prompts(), panel_size=10, seed=7)
    second = select_stability_panel(load_prompts(), panel_size=10, seed=7)

    assert [prompt["id"] for prompt in first] == [prompt["id"] for prompt in second]
