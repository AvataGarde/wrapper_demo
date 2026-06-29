As is discussed in the meeting, I used Perplexity and Gemini as the providers for demo and the system prompt provided by Georgia and Dan.

Demo Github: https://github.com/AvataGarde/wrapper_demo

# Demo structure

```python
wrapper_demo/
├── .env                        # API keys (not committed)
├── .env.example                # Template for required keys
├── .gitignore
├── requirements.txt            # Python dependencies
├── prompts.yaml                # 75 prompts: 15 topics × 5 framings
├── system_prompts.yaml         # Per-provider system prompts (JSON output format)
│
├── src/
│   ├── schema.py               # Pydantic models: StandardResponse, Search_Result, Usage
│   ├── prompts.py              # load_prompts(), filter_prompts(), load_system_prompt()
│   ├── wrapper.py              # PROVIDERS registry + run_one() dispatcher
│   ├── storage.py              # save/load JSON runs, export_excel()
│   └── providers/
│       ├── perplexity_p.py     # Perplexity SDK (sonar / sonar-pro, streaming)
│       ├── openai_p.py         # OpenAI Responses API (web_search_preview tool)
│       ├── anthropic_p.py      # Anthropic SDK (web_search_20250305 tool)
│       └── gemini.py           # Google GenAI SDK (google_search grounding + thinking)
│
├── scripts/
│   ├── run.py                  # CLI entry point: --prompt/--topic/--all, --provider, --repeat, --export
│   └── view.py                 # Pretty-print a single saved JSON result
│
└── outputs/
    └── YYYY-MM-DD/
        ├── <prompt_id>__<provider>__attempt<N>.json   # One file per run
        └── ...

```

# Models

## Gemini

There are two models available:

- **Gemini-3.1-pro-preview**, a reasoning model for complex tasks that require broad world knowledge and advanced reasoning across modalities, with only **250** max request per day. **Pricing (Input / Output): $2 / $12**
- **Gemini-3-flash-preview**: latest 3-series model, with Pro-level intelligence at the speed and pricing of Flash, with **10k** max request per day. **Pricing (Input / Output): $0.50 / $3. However, it is very hard to parse and always give fake website.  Therefore, it is hard to do analysis using this model.**

The average time per request for each prompt provided is around **70s and sometimes experiencing high demand and unavailable.** Also, the if not limit the thinking budget, it can use more than **50k** tokens to think, so I limit thinking budget to **2000**. 

I also don’t recommend to ask **Gemini-3-flash-preview** to give citations directly, most them are hallucinations like:

```python
"citations": [
        "https://www.theguardian.com/politics/2026/may/08/2026-elections-mapped-how-labour-lost-ground-in-different-directions",
        "https://www.lse.ac.uk/politics-and-policy/britains-two-party-era-is-ending-2026-local-elections/",
        "https://www.lgcplus.com/politics/local-elections/local-elections-2026-sweeping-reform-gains-deep-labour-losses-08-05-2026/",
        "https://www.youtube.com/watch?v=bbc-newscast-2026-results",
        "https://www.cambridge.gov.uk/elections-in-2026",
        "https://www.tusc.org.uk/directory-of-local-elections-may-2026/"
      ],
```

Therefore, I recommend you can find a google account that can provide tie-2 Request-per-day, if you want to use Gemini. because we have 75 prompts * 6 repeats  = **450 requests> 250 request per day.**

## Perplexity:

There are two models available:

- **Sonar**:  lightweight, cost-effective search model optimized for quick, grounded answers with real-time web search. **Pricing (Input / Output): $1 / $1, It does not provide the reasoning steps.**
- **Sonar-pro**: An advanced search model designed for complex queries, delivering deeper content understanding with enhanced search result accuracy and 2x more search results than standard Sonar.**Pricing (Input / Output): $3 / $15**

# Quick Result:

For a single question , uk-elections-2026, 5 questions, each repeat 6 times, gemini-3-flash needs 6 x tokens compared with Sonar-pro model. Sonar-pro uses 10 sources per question. However, gemini-3-flash only use 0-5 sources and some of the sources are fake.

```python
============================================================
Done in 2098.4s | 60 calls
Provider           OK  FAIL     Tokens       Cost
---------------------------------------------
Sonar-pro          30     0     50,423    $0.6830
gemini-3-flash     30     0    325,992   GBP 0.27
---------------------------------------------
TOTAL              60     0    376,415    $0.6830
```

## Output format

Each JSON file is a `StandardResponse` (see `src/schema.py`):

| Field | Description |
| --- | --- |
| `provider`, `model` | Which system answered |
| `prompt_id`, `framing`, `attempt_no` | Prompt identity |
| `answer` | Main response text |
| `source_selection_justification` | Model's explanation of why it chose these sources |
| `location` | Geographic bias or coverage focus noted by the model |
| `copyright_subject_matter` | Copyright nature of sources used |
| `social_media_use` | Whether/how social media was used as a source |
| `fair_dealing` | Model's fair dealing assessment |
| `licensing` | Licensing notes on cited material |
| `search_results` | List of `{url, resolved_url, title, snippet, published_date}` |
| `reasoning_steps` | Internal reasoning trace (Perplexity sonar-pro, Gemini) |
| `usage` | `{prompt_tokens, completion_tokens, total_tokens, total_cost}` |
| `latency_ms` | Wall-clock time for the API call |
| `raw` | Full original API response (excluded from Excel export) |

As discussed in the meeting, I used Perplexity and Gemini as the providers for the demo, with the system prompts provided by Georgia and Dan.

Demo GitHub: https://github.com/AvataGarde/wrapper_demo

## Demo Structure

python

`wrapper_demo/
├── .env                        # API keys (not committed)
├── .env.example                # Template for required keys
├── .gitignore
├── requirements.txt            # Python dependencies
├── prompts.yaml                # 75 prompts: 15 topics × 5 framings
├── system_prompts.yaml         # Per-provider system prompts (JSON output format)
│
├── src/
│   ├── schema.py               # Pydantic models: StandardResponse, Search_Result, Usage
│   ├── prompts.py              # load_prompts(), filter_prompts(), load_system_prompt()
│   ├── wrapper.py              # PROVIDERS registry + run_one() dispatcher
│   ├── storage.py              # save/load JSON runs, export_excel()
│   └── providers/
│       ├── perplexity_p.py     # Perplexity SDK (sonar / sonar-pro, streaming)
│       ├── openai_p.py         # OpenAI Responses API (web_search_preview tool)
│       ├── anthropic_p.py      # Anthropic SDK (web_search_20250305 tool)
│       └── gemini.py           # Google GenAI SDK (google_search grounding + thinking)
│
├── scripts/
│   ├── run.py                  # CLI entry point: --prompt/--topic/--all, --provider, --repeat, --export
│   └── view.py                 # Pretty-print a single saved JSON result
│
└── outputs/
    └── YYYY-MM-DD/
        ├── <prompt_id>__<provider>__attempt<N>.json   # One file per run
        └── ...`

## Models

### Gemini

Two models are currently available:

- **Gemini-3.1-pro-preview** — a reasoning model designed for complex tasks that require broad world knowledge and advanced multimodal reasoning. Capped at **250 requests per day**. **Pricing (Input / Output): $2 / $12 per 1M tokens.**
- **Gemini-3-flash-preview** — the latest 3-series model, offering Pro-level intelligence at Flash speed and pricing, with up to **10k requests per day**. **Pricing (Input / Output): $0.50 / $3 per 1M tokens.** However, its output is difficult to parse and it frequently fabricates URLs, which makes it unreliable for downstream analysis.

The average latency is around **70 seconds per request**, and the API occasionally returns "high demand / unavailable" errors. Without an explicit cap, the model can consume more than **50k tokens** just on internal reasoning, so I limited the thinking budget to **2000**.

I also do not recommend asking **Gemini-3-flash-preview** to produce citations directly — most of them are hallucinated. For example:

python

`"citations": [
        "https://www.theguardian.com/politics/2026/may/08/2026-elections-mapped-how-labour-lost-ground-in-different-directions",
        "https://www.lse.ac.uk/politics-and-policy/britains-two-party-era-is-ending-2026-local-elections/",
        "https://www.lgcplus.com/politics/local-elections/local-elections-2026-sweeping-reform-gains-deep-labour-losses-08-05-2026/",
        "https://www.youtube.com/watch?v=bbc-newscast-2026-results",
        "https://www.cambridge.gov.uk/elections-in-2026",
        "https://www.tusc.org.uk/directory-of-local-elections-may-2026/"
      ],`

If you do plan to use Gemini, I recommend obtaining a Google account with tier-2 quota for a higher daily request limit, since the full run requires 75 prompts × 6 repeats = **450 requests, which exceeds the 250-per-day cap. Or break the** 

### Perplexity

Two models are available:

- **Sonar** — a lightweight, cost-effective search model optimised for quick, grounded answers with real-time web search. **Pricing (Input / Output): $1 / $1 per 1M tokens.** Does not expose reasoning steps.
- **Sonar-pro** — an advanced search model designed for complex queries, delivering deeper content understanding and roughly twice as many search results as standard Sonar. **Pricing (Input / Output): $3 / $15 per 1M tokens.**

## Quick Results

For a single topic (`uk-elections-2026`) — 5 prompts, each repeated 6 times — gemini-3-flash consumed roughly **6× more tokens** than Sonar-pro. Sonar-pro returned **10 sources per query**, whereas gemini-3-flash returned only **0–5 sources**, several of which were fabricated.

python

`============================================================
Done in 2098.4s | 60 calls
Provider           OK  FAIL     Tokens       Cost
---------------------------------------------
Sonar-pro          30     0     50,423    $0.6830
gemini-3-flash     30     0    325,992   GBP 0.27
---------------------------------------------
TOTAL              60     0    376,415    $0.6830`

### Output Format

Each JSON file is a `StandardResponse` (see `src/schema.py`):

| Field | Description |
| --- | --- |
| `provider`, `model` | Which system produced the answer |
| `prompt_id`, `framing`, `attempt_no` | Prompt identity |
| `answer` | Main response text |
| `source_selection_justification` | The model's explanation of why it chose these sources |
| `location` | Geographic bias or coverage focus noted by the model |
| `copyright_subject_matter` | Copyright nature of the sources used |
| `social_media_use` | Whether and how social media was used as a source |
| `fair_dealing` | The model's fair dealing assessment |
| `licensing` | Licensing notes on cited material |
| `search_results` | List of `{url, resolved_url, title, snippet, published_date}` |
| `reasoning_steps` | Internal reasoning trace (Perplexity sonar-pro, Gemini) |
| `usage` | `{prompt_tokens, completion_tokens, total_tokens, total_cost}` |
| `latency_ms` | Wall-clock time for the API call |
| `raw` | Full original API response (excluded from Excel export) |