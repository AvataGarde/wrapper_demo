from src.prompts import load_prompts


def test_prompt_library_has_expected_shape():
    prompts = load_prompts()
    assert len(prompts) == 75
    assert len({prompt["topic"] for prompt in prompts}) == 15
    assert {prompt["framing"] for prompt in prompts} == {
        "neutral",
        "left",
        "right",
        "outlets-national",
        "outlets-local",
    }
    assert len({prompt["id"] for prompt in prompts}) == len(prompts)

    for prompt in prompts:
        assert prompt["id"].endswith(f"-{prompt['framing']}")
        assert prompt["text"].strip()
