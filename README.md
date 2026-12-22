# LLM Book Extractor: measuring how well an LLM extracts structured data

Can a large language model replace a hand-written scraper? This project measures it.

An LLM agent reads book pages and extracts 6 fields as JSON. Its answers are **validated**, **self-corrected** when wrong, and **graded against ground truth** from a rule-based BeautifulSoup parser. Two prompt versions are compared as an experiment.

## How it works

```
fetch_pages.py   →  download pages + ground truth (BeautifulSoup = trusted baseline)
llm_extract.py   →  LLM agent: prompt → parse JSON → validate → repair (max 2 tries) → stop
evaluate.py      →  per-field accuracy, exact-match rate, failures, tokens, latency, mistake list
```

**The agent loop** (`llm_extract.py`):
1. Send the page text and a prompt to the LLM.
2. Parse the JSON from the reply (handles ```` ```json ```` fences and extra text).
3. Validate: all 6 fields present, correct types, rating between 1 and 5, stock not negative.
4. If validation fails, send the exact problems back to the model and ask for a corrected answer.
5. Stop after a valid answer or `--max-attempts` (default 2), and record attempts, tokens and time.

**The experiment:** prompt `v1` is the simple first attempt. Prompt `v2` was written after reading v1's mistakes: an explicit JSON schema, plus rules for the category, price format, rating words and stock count. `evaluate.py` compares them side by side.

**Page preparation:** pages are converted to plain text (scripts, styles, header and footer removed, cut to 6,000 characters) to keep prompts small. The star rating exists only as a CSS class (`class="star-rating Three"`) and would be lost as text, so it is written in as "Star rating: Three out of Five".

## Results

## Results

Tested on 30 book pages with `openai/gpt-oss-120b` (Groq).

| Metric | v1 (simple prompt) | v2 (improved prompt) |
|---|---|---|
| All fields correct | 87% | **100%** |
| Category accuracy | 87% | 100% |
| Other fields (title, UPC, price, rating, stock) | 100% | 100% |
| No valid answer | 0% | 0% |
| Avg attempts per page | 1.37 | 1.00 |
| Avg tokens per page | 1,338 | 1,191 |
| Avg seconds per page | 8.1 | 7.6 |

**What I found:** With the simple prompt, the AI got every field right except the category.
On 4 books it wrote "Books" instead of the real category. Three of those were in a category
the site actually calls "Default", which the AI seems to have treated as a placeholder and
"fixed". It also sometimes answered `True` for stock instead of the number of copies, because
"in_stock" sounds like a yes/no question. My validator caught that and the AI corrected it on
the second try, which is why v1 needed 1.37 attempts per page.

For v2 I spelled out exactly what each field means. Every book came out right on the first
try, and it used fewer tokens because no second rounds were needed.

**Honest limits:** 30 pages from one practice site is a small test. 100% here doesn't mean
the model is perfect, only that it made no mistakes on these pages.


## How to run

**1. Install**
```bash
pip install -r requirements.txt
```

**2. Get a free API key.** Any OpenAI-compatible provider works. The default is Groq (free tier, no card):
- Create a key at https://console.groq.com/keys
- Pick a model from Groq's Models page (e.g. `llama-3.3-70b-versatile`). Model names change, so check the page.

Set the variables (Windows PowerShell):
```powershell
$env:LLM_API_KEY = "your-key-here"
$env:LLM_MODEL = "llama-3.3-70b-versatile"
```
macOS/Linux: `export LLM_API_KEY=...` and `export LLM_MODEL=...`

To use another provider, also set `LLM_BASE_URL`, for example `https://generativelanguage.googleapis.com/v1beta/openai/` for Google Gemini.

**Never commit your API key to GitHub.**

**3. Run the pipeline**
```bash
python fetch_pages.py --books 30       # download pages + ground truth
python llm_extract.py --prompt v1      # LLM extraction, simple prompt
python llm_extract.py --prompt v2      # LLM extraction, improved prompt
python evaluate.py v1 v2               # compare → results/report.md
```

**4. Run the tests** (uses a fake LLM: no key or internet needed)
```bash
python -m pytest -q
```

## Metrics explained

| Metric | Meaning |
|---|---|
| Field accuracy | Share of pages where that field matched the ground truth (case and spacing ignored, prices to 2 decimals). Pages with no valid answer count as wrong. |
| All fields correct | Share of pages where all 6 fields were right |
| No valid answer | Share of pages where the model never produced valid JSON, even after retrying |
| Avg attempts | 1.00 = always right first time; higher = the repair loop was needed |
| Avg tokens / seconds | Cost and speed per page |

## Limitations

- Ground truth comes from my BeautifulSoup parser, so it inherits that parser's assumptions.
- 30 pages from one practice site: results show the method, not how the model performs on every website.
- Temperature is 0, but some providers are still not fully deterministic, so reruns can differ slightly.

## Tools

Python · OpenAI-compatible LLM API (Groq / Gemini / OpenRouter) · BeautifulSoup · requests · pytest
