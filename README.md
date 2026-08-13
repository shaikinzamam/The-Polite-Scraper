# Polite Scraper

A starter project for a web scraper that caches downloaded HTML and writes structured run output.

## Target classification

- **Target:** [Books to Scrape](https://books.toscrape.com/), a public sandbox created for scraping practice.
- **Scope:** Only the first three catalogue pages.
- **Expected result:** 60 books (about 20 books per catalogue page).
- **robots.txt check:** `https://books.toscrape.com/robots.txt` returned HTTP 404 when checked on 2026-08-13. A missing `robots.txt` file is not treated as permission to scrape. The scraper remains limited to this practice sandbox and follows the politeness rules described in the assignment.
- **Data collected:** Book title, product URL, original price text, normalized GBP price, availability, rating, description, source catalogue page, and fetch timestamp.

I will not reuse this code on another site without checking its rules and terms first.

## Run

```bash
python src/main.py
```
