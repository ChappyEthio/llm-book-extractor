"""
Shared helpers:
  - parse_ground_truth(): the trusted BeautifulSoup parser (our "correct answers")
  - html_to_text():       turns a web page into plain text for the LLM
"""

import re

from bs4 import BeautifulSoup

RATING_WORDS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}

# The fields we want the LLM to extract, and the Python type each must have
FIELDS = {
    "title": str,
    "category": str,
    "upc": str,
    "price_gbp": float,
    "rating": int,
    "in_stock": int,
}


def parse_ground_truth(html):
    """Extract the fields with CSS selectors. This is the rule-based baseline
    we trust, so we use it as ground truth to grade the LLM."""
    soup = BeautifulSoup(html, "html.parser")

    table = {}
    for row in soup.select("table.table-striped tr"):
        table[row.th.get_text(strip=True)] = row.td.get_text(strip=True)

    title = soup.select_one("div.product_main h1")
    rating = soup.select_one("div.product_main p.star-rating")
    breadcrumb = soup.select("ul.breadcrumb li a")

    price = re.sub(r"[^\d.]", "", table.get("Price (incl. tax)", ""))
    stock = re.search(r"\d+", table.get("Availability", ""))

    return {
        "title": title.get_text(strip=True) if title else None,
        "category": breadcrumb[2].get_text(strip=True) if len(breadcrumb) > 2 else None,
        "upc": table.get("UPC"),
        "price_gbp": float(price) if price else None,
        "rating": RATING_WORDS.get(rating["class"][1]) if rating else None,
        "in_stock": int(stock.group()) if stock else 0,
    }


def html_to_text(html, max_chars=6000):
    """Turn a web page into short plain text for the LLM.

    Removes scripts, styles, headers and footers, keeps one line per piece
    of text, and cuts the result to max_chars so the prompt stays cheap.
    """
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "header", "footer", "noscript"]):
        tag.decompose()

    # The star rating is only a CSS class (e.g. class="star-rating Three"),
    # which get_text() would lose. Write it into the text so the LLM can see it.
    for rating in soup.select("p.star-rating"):
        words = [c for c in rating.get("class", []) if c in RATING_WORDS]
        if words:
            rating.string = f"Star rating: {words[0]} out of Five"

    lines = [line.strip() for line in soup.get_text("\n").splitlines()]
    text = "\n".join(line for line in lines if line)
    return text[:max_chars]
