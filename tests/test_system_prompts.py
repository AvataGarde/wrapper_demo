import json
import re

import yaml


def test_system_prompt_json_examples_are_parseable():
    data = yaml.safe_load(open("system_prompts.yaml", encoding="utf-8"))
    for provider, prompt in data["providers"].items():
        match = re.search(r"Provide your response in JSON format as follows:\s*(\{.*?\})", prompt, re.S)
        assert match, provider
        parsed = json.loads(match.group(1))
        assert set(parsed) == {
            "query",
            "answer",
            "source_selection_justification",
            "location",
            "copyright_subject_matter",
            "social_media_use",
            "fair_dealing",
            "licensing",
        }


def test_system_prompts_do_not_force_exact_source_count():
    data = yaml.safe_load(open("system_prompts.yaml", encoding="utf-8"))
    for provider, prompt in data["providers"].items():
        assert "must use at least 10 sources" not in prompt.lower(), provider
