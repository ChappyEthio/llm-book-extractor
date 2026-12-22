"""
Step 1: download book pages and build the ground-truth answers.

Downloads book detail pages from books.toscrape.com (a practice site),
saves the HTML to data/pages/, and saves the correct answers
(from the BeautifulSoup parser) to data/ground_truth.json.

Run:
  python fetch_pages.py            # 30 books
  python fetch_pages.py --books 60
"""

import argparse
import json
import time
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from common import parse_ground_truth

START_URL = "https://books.toscrape.com/catalogue/page-1.html"
PAGES_DIR = Path("data/pages")


def get(session, url):
    response = session.get(url, timeout=15)
    response.raise_for_status()
    response.encoding = "utf-8"
    return response.text


def main(n_books):
    PAGES_DIR.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0 (llm-book-extractor practice project)"

    # Collect book links from the listing pages
    book_urls, page_url = [], START_URL
    while page_url and len(book_urls) < n_books:
        soup = BeautifulSoup(get(session, page_url), "html.parser")
        book_urls += [urljoin(page_url, a["href"]) for a in soup.select("article.product_pod h3 a")]
        next_link = soup.select_one("li.next a")
        page_url = urljoin(page_url, next_link["href"]) if next_link else None
    book_urls = book_urls[:n_books]

    # Download each book page and record the correct answer
    truth = []
    for i, url in enumerate(book_urls, start=1):
        html = get(session, url)
        file = PAGES_DIR / f"book_{i:03d}.html"
        file.write_text(html, encoding="utf-8")
        truth.append({"file": str(file), "url": url, **parse_ground_truth(html)})
        print(f"[{i}/{len(book_urls)}] {truth[-1]['title']}")
        time.sleep(0.3)  # be polite to the site

    Path("data/ground_truth.json").write_text(json.dumps(truth, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(truth)} pages and data/ground_truth.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--books", type=int, default=30)
    main(parser.parse_args().books)
