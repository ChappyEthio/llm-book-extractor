"""
Tests run with a FAKE LLM, so they need no API key and no internet.
Run:  python -m pytest -q
"""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import evaluate  # noqa: E402
import llm_extract  # noqa: E402
from common import html_to_text, parse_ground_truth  # noqa: E402

HTML = (ROOT / "tests/fixtures/book.html").read_text(encoding="utf-8")
GOOD = {"title": "A Light in the Attic", "category": "Poetry", "upc": "a897fe39b1053632",
        "price_gbp": 51.77, "rating": 3, "in_stock": 22}


class FakeLLM:
    """Pretends to be the OpenAI client and returns pre-written replies in order."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, model, messages, temperature):
        self.calls.append([dict(m) for m in messages])
        text = self.replies.pop(0)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
            usage=SimpleNamespace(total_tokens=100),
        )


# --- ground truth and page text -------------------------------------------
def test_ground_truth_parser():
    assert parse_ground_truth(HTML) == GOOD


def test_page_text_keeps_content_and_rating_but_drops_noise():
    text = html_to_text(HTML)
    assert "A Light in the Attic" in text and "a897fe39b1053632" in text
    assert "Star rating: Three out of Five" in text  # rating survives as text
    assert "tracking" not in text and "Footer text" not in text


# --- validation -------------------------------------------------------------
def test_validate_accepts_good_record():
    assert llm_extract.validate(GOOD) == []


def test_validate_catches_wrong_types_and_ranges():
    bad = dict(GOOD, price_gbp="£51.77", rating=7)
    del bad["upc"]
    problems = " ".join(llm_extract.validate(bad))
    assert "'upc' is missing" in problems
    assert "'price_gbp' must be a number" in problems
    assert "'rating' must be between 1 and 5" in problems


def test_parse_json_handles_code_fences():
    reply = "Here you go:\n```json\n" + json.dumps(GOOD) + "\n```"
    assert llm_extract.parse_json(reply) == GOOD


# --- the self-correcting loop ------------------------------------------------
def test_extract_first_try():
    llm = FakeLLM([json.dumps(GOOD)])
    record, info = llm_extract.extract("page", llm, "fake-model")
    assert record == GOOD and info["attempts"] == 1 and info["tokens"] == 100


def test_extract_repairs_a_bad_answer():
    bad = dict(GOOD, rating="Three")  # wrong type on the first try
    llm = FakeLLM([json.dumps(bad), json.dumps(GOOD)])
    record, info = llm_extract.extract("page", llm, "fake-model")
    assert record == GOOD and info["attempts"] == 2
    # the second request must tell the model what was wrong
    feedback = llm.calls[1][-1]["content"]
    assert "'rating' must be an integer" in feedback


def test_extract_gives_up_after_max_attempts():
    llm = FakeLLM(["not json", "still not json"])
    record, info = llm_extract.extract("page", llm, "fake-model", max_attempts=2)
    assert record is None and info["attempts"] == 2 and len(info["errors"]) == 2


# --- evaluation --------------------------------------------------------------
def test_scoring():
    truth = [dict(GOOD, file="a"), dict(GOOD, file="b"), dict(GOOD, file="c")]
    predictions = {"items": [
        {"file": "a", "prediction": dict(GOOD, title="  a light IN the attic "), "attempts": 1, "tokens": 10},
        {"file": "b", "prediction": dict(GOOD, category="Books"), "attempts": 2, "tokens": 20},
        {"file": "c", "prediction": None, "attempts": 2, "tokens": 30},
    ]}
    result = evaluate.score(truth, predictions)
    assert result["exact_match"] == 1 / 3          # only "a" fully right (case/spaces ignored)
    assert result["field_accuracy"]["category"] == 1 / 3
    assert result["failed"] == 1 / 3
    assert result["mistakes"] == [("b", "category", "Poetry", "Books")]
