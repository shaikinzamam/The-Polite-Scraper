# The Polite Scraper

## Project overview

The Polite Scraper is a small Python program that processes the first three catalogue pages of [Books to Scrape](https://books.toscrape.com/). It discovers 60 book pages, extracts their details, normalizes prices, validates each record with Pydantic, and saves structured JSON output. It uses HTML caching, polite request delays, retry rules, and page-level failure handling so development runs are both responsible and resilient.

## Target classification

- **Target:** https://books.toscrape.com/
- **Site type:** A public practice sandbox created for learning web scraping.
- **Scope:** The first three catalogue pages only.
- **Expected result:** 60 books, with about 20 books per catalogue page.
- **robots.txt result:** `https://books.toscrape.com/robots.txt` returned HTTP 404 when checked on 2026-08-13. A missing `robots.txt` file is not treated as permission to scrape.
- **Data collected:** `title`, `product_url`, `price_text`, `price_gbp`, `availability_text`, `rating_text`, `description`, `source_page`, and `fetched_at`.

I will not reuse this code on another site without checking its rules and terms first.

## Tech stack

- Python 3.10+
- requests
- BeautifulSoup
- Pydantic

## Installation

Create a virtual environment from the project root:

```powershell
python -m venv .venv
```

Activate it on Windows:

```powershell
.venv\Scripts\activate
```

Install the dependencies:

```powershell
pip install -r requirements.txt
```

## Run

Normal run:

```powershell
python src/main.py
```

Failure test:

```powershell
python src/main.py --test-failure
```

The failure-test flag adds one clearly nonexistent book URL locally. It proves that the scraper records a broken page and finishes without adding the fake URL to the valid books.

## Pipeline

```text
fetch
  → cache
  → discover
  → extract
  → normalize
  → validate
  → store
  → report
```

## Record schema

This is a real record from `output/books.json`:

```json
{
  "title": "Penny Maybe",
  "product_url": "https://books.toscrape.com/catalogue/penny-maybe_965/index.html",
  "price_text": "£33.29",
  "price_gbp": 33.29,
  "availability_text": "In stock (18 available)",
  "rating_text": "Three",
  "description": "Sent to yet another foster family, Penny decides that the way to claim a sense of self is to swim Lake Ontario. Although this seems impossible, she finds the courage to ask her physics teacher to be her coach, and wins the support of her new foster mother.",
  "source_page": "https://books.toscrape.com/catalogue/page-2.html",
  "fetched_at": "2026-08-13T16:04:13.896921+00:00"
}
```

## Politeness rules

- Every request sends the identifying User-Agent `FlyRankInternship-A9/1.0` with the GitHub repository URL.
- Requests use a 10-second timeout and accept only HTTP 200 as successful HTML.
- The scraper waits at least 500 ms after every real HTTP request.
- Cached pages are read locally and do not create another network request or delay.
- HTTP 403 and 404 responses are not retried.
- Timeouts, connection failures, and HTTP 5xx responses are retried exactly once.

## Caching

The first successful request saves its HTML under `cache/`. Future development runs read that file instead of repeatedly requesting the practice server. The cache is ignored by Git so hundreds of downloaded HTML files are not published.

## Validation

The original `price_text`, such as `£33.29`, is preserved while `price_gbp` stores the numeric value `33.29`. Pydantic validates every record before storage. Valid records go to `output/books.json`, while validation failures and their reasons go to `output/errors.json`. The canonical `product_url` is used for deduplication, so repeated runs remain idempotent and produce 60 unique records rather than appending duplicates.

## Failure handling

Each detail page is fetched and extracted independently. If one page fails, its URL and reason are logged, the page is skipped, and the remaining books continue processing. A normal run produces 60 valid records with `failed_pages=0`. The opt-in failure test keeps all 60 real books and records `failed_pages=1` for the fake 404 URL.

## Output files

- `output/books.json` contains the unique validated book records.
- `output/errors.json` contains records that failed Pydantic validation and the reasons.
- `output/run-report.json` contains timing, cache, fetch, validation, and page-failure statistics for the latest run.

## Run report

This is the real `output/run-report.json` from a normal cached run:

```json
{
  "start_time": "2026-08-13T16:04:12.664062+00:00",
  "duration_seconds": 1.817,
  "pages_fetched": 0,
  "cache_hits": 63,
  "valid_records": 60,
  "invalid_records": 0,
  "failed_pages": 0,
  "failure_test": false,
  "failures": []
}
```

## Browser note

The core assignment does not need Selenium or Playwright because the required book data already exists in the HTML returned by the server. A browser would add unnecessary time, memory use, and complexity.

## Ethics note

I would prefer an official API whenever a site provides one. I would never use a scraper to bypass a login, paywall, or technical block. I would collect only the information the project actually needs and check the site's rules and terms before starting.

## Honest limitation

The CSS selectors depend on the current Books to Scrape HTML structure. If the website changes its page layout or class names, the selectors may need to be updated.
