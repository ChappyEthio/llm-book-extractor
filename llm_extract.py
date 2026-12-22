"""
Step 2: extract book data with an LLM, with a self-correcting loop.

For each saved page, the agent:
  1. sends the page text to the LLM with a prompt
  2. parses the reply as JSON
  3. validates it (all fields present, right types, sensible values)
  4. if something is wrong, tells the LLM exactly what failed and asks
     for a corrected answer (up to --max-attempts times), then stops

Works with any OpenAI-compatible API (OpenRouter, Groq, Gemini, OpenAI...).
Set these environment variables first (see README):
  LLM_API_KEY   your API key
  LLM_BASE_URL  the provider's OpenAI-compatible URL
  LLM_MODEL     the model name

Run:
  python llm_extract.py --prompt v1
  python llm_extract.py --prompt v2
"""

import argparse
import json
import os
import re
import time
from pathlib import Path

from common import FIELDS, html_to_text

SYSTEM = "You extract structured data from web pages. Reply with one JSON object only."

PROMPTS = {
    # v1: the simple, obvious prompt (our first attempt)
    "v1": (
        "Extract the book's title, category, upc, price_gbp, rating and in_stock "
        "from this page. Return JSON.\n\nPAGE:\n{page}"
    ),
    # v2: the improved prompt, written after reading v1's failures
    "v2": (
        "Extract data about the ONE book this page is about.\n"
        "Return exactly this JSON object and nothing else:\n"
        '{{"title": string, "category": string, "upc": string, '
        '"price_gbp": number, "rating": integer, "in_stock": integer}}\n\n'
        "Rules:\n"
        "- title: the full title exactly as written on the page.\n"
        "- category: the genre shown in the breadcrumb after 'Books' (e.g. 'Poetry'), not 'Books'.\n"
        "- upc: the UPC code from the product information table.\n"
        "- price_gbp: the price including tax as a number, without the £ sign (e.g. 51.77).\n"
        "- rating: the star rating as a number from 1 to 5 (e.g. 'Three' -> 3).\n"
        "- in_stock: the number of copies available (e.g. 'In stock (22 available)' -> 22). Use 0 if none.\n\n"
        "PAGE:\n{page}"
    ),
}


# ---------------------------------------------------------------------------
# Talking to the LLM
# ---------------------------------------------------------------------------
def make_client():
    from openai import OpenAI  # imported here so tests can run without it

    return OpenAI(
        api_key=os.environ["LLM_API_KEY"],
        base_url=os.environ.get("LLM_BASE_URL", "https://api.groq.com/openai/v1"),
    )


def call_llm(client, model, messages):
    """Send messages, return (reply text, tokens used)."""
    response = client.chat.completions.create(model=model, messages=messages, temperature=0)
    usage = getattr(response, "usage", None)
    tokens = usage.total_tokens if usage else 0
    return response.choices[0].message.content or "", tokens


# ---------------------------------------------------------------------------
# Checking the LLM's answer
# ---------------------------------------------------------------------------
def parse_json(reply):
    """Pull the JSON object out of the reply, even if the model wrapped it
    in ```json fences or added a sentence around it."""
    match = re.search(r"\{.*\}", reply, re.DOTALL)
    if not match:
        raise ValueError("no JSON object found in the reply")
    return json.loads(match.group())


def validate(record):
    """Return a list of problems. An empty list means the record is valid."""
    problems = []
    for field, expected_type in FIELDS.items():
        value = record.get(field)
        if value is None:
            problems.append(f"'{field}' is missing")
        elif expected_type is float and not isinstance(value, (int, float)):
            problems.append(f"'{field}' must be a number, got {value!r}")
        elif expected_type is int and (not isinstance(value, int) or isinstance(value, bool)):
            problems.append(f"'{field}' must be an integer, got {value!r}")
        elif expected_type is str and not isinstance(value, str):
            problems.append(f"'{field}' must be a string, got {value!r}")
    if isinstance(record.get("rating"), int) and not 1 <= record["rating"] <= 5:
        problems.append(f"'rating' must be between 1 and 5, got {record['rating']}")
    if isinstance(record.get("in_stock"), int) and record["in_stock"] < 0:
        problems.append("'in_stock' cannot be negative")
    return problems


# ---------------------------------------------------------------------------
# The self-correcting extraction loop
# ---------------------------------------------------------------------------
def extract(page_text, client, model, prompt_version="v2", max_attempts=2):
    """Extract one book. Returns (record or None, info about the run)."""
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": PROMPTS[prompt_version].format(page=page_text)},
    ]
    info = {"attempts": 0, "tokens": 0, "errors": []}
    start = time.time()

    for attempt in range(1, max_attempts + 1):
        info["attempts"] = attempt
        reply, tokens = call_llm(client, model, messages)
        info["tokens"] += tokens

        try:
            record = parse_json(reply)
            problems = validate(record)
        except (ValueError, json.JSONDecodeError) as error:
            record, problems = None, [f"invalid JSON: {error}"]

        if not problems:
            info["seconds"] = round(time.time() - start, 2)
            return record, info

        # Tell the model exactly what was wrong and ask again
        info["errors"].append(problems)
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": "Your answer had these problems: " + "; ".join(problems)
                       + ". Return the corrected JSON object only.",
        })

    info["seconds"] = round(time.time() - start, 2)
    return None, info  # gave up after max_attempts


def main(prompt_version, limit, max_attempts):
    model = os.environ["LLM_MODEL"]
    client = make_client()
    truth = json.loads(Path("data/ground_truth.json").read_text(encoding="utf-8"))[:limit]

    predictions = []
    for i, item in enumerate(truth, start=1):
        text = html_to_text(Path(item["file"]).read_text(encoding="utf-8"))
        try:
            record, info = extract(text, client, model, prompt_version, max_attempts)
        except Exception as error:  # network/API error: record it and keep going
            record, info = None, {"attempts": 0, "tokens": 0, "errors": [[f"API error: {error}"]], "seconds": 0}
        predictions.append({"file": item["file"], "prediction": record, **info})
        status = "ok" if record else "FAILED"
        print(f"[{i}/{len(truth)}] {status}  attempts={info['attempts']}  {item['title'][:50]}")

    Path("results").mkdir(exist_ok=True)
    out = Path(f"results/predictions_{prompt_version}.json")
    out.write_text(json.dumps({"model": model, "prompt": prompt_version, "items": predictions},
                              indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt", choices=PROMPTS, default="v2")
    parser.add_argument("--limit", type=int, default=30, help="how many pages to process")
    parser.add_argument("--max-attempts", type=int, default=2)
    args = parser.parse_args()
    main(args.prompt, args.limit, args.max_attempts)
