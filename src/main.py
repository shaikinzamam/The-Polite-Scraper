from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from urllib.parse import urljoin
import time

import requests
from bs4 import BeautifulSoup
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

BASE_URL = "https://books.toscrape.com/"
START_URL = "https://books.toscrape.com/catalogue/page-1.html"

CACHE_DIR = Path("cache")
OUTPUT_DIR = Path("output")
BOOKS_FILE = OUTPUT_DIR / "books.json"
ERRORS_FILE = OUTPUT_DIR / "errors.json"
RUN_REPORT_FILE = OUTPUT_DIR / "run-report.json"

FAKE_BOOK_URL = (
    "https://books.toscrape.com/catalogue/"
    "stage-5-fake-book-does-not-exist/index.html"
)

HEADERS = {
    "User-Agent": "FlyRankInternship-A9/1.0 (+https://github.com/shaikinzamam/polite-scraper)"
}

TIMEOUT = 10
DELAY = 0.5


class PageFetchError(Exception):
    pass


class BookRecord(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    title: str
    product_url: str
    price_text: str
    price_gbp: float
    availability_text: str
    rating_text: str
    description: str | None
    source_page: str
    fetched_at: str

    @field_validator("product_url")
    @classmethod
    def product_url_must_use_https(cls, value):
        if not value.startswith("https://"):
            raise ValueError("product_url must start with https://")
        return value


def cache_path_for_page(page_number):
    return CACHE_DIR / f"catalogue-page-{page_number}.html"


def cache_path_for_book(book_number):
    return CACHE_DIR / f"book-{book_number:03d}.html"


def fetch_html(url, cache_file, label, run_stats):
    CACHE_DIR.mkdir(exist_ok=True)

    if cache_file.exists():
        html = cache_file.read_text(encoding="utf-8")

        run_stats["cache_hits"] += 1
        print(f"CACHE HIT {label}")
        return html

    for attempt in range(2):
        print(f"FETCH {label} attempt={attempt + 1}")

        try:
            response = requests.get(
                url,
                headers=HEADERS,
                timeout=TIMEOUT
            )
        except (requests.Timeout, requests.ConnectionError) as error:
            # Wait before a retry or before moving to another real request.
            time.sleep(DELAY)

            if attempt == 0:
                print(f"RETRY {label} reason={type(error).__name__}")
                continue

            raise PageFetchError(
                f"{type(error).__name__}: {error}"
            ) from error
        except requests.RequestException as error:
            time.sleep(DELAY)
            raise PageFetchError(
                f"{type(error).__name__}: {error}"
            ) from error

        # Every real HTTP request is followed by the politeness delay.
        time.sleep(DELAY)

        if response.status_code == 200:
            response.encoding = "utf-8"
            html = response.text

            cache_file.write_text(
                html,
                encoding="utf-8"
            )

            run_stats["pages_fetched"] += 1
            print(f"status={response.status_code}")
            print(f"response_size={len(response.content)} bytes")
            return html

        if 500 <= response.status_code <= 599 and attempt == 0:
            print(f"RETRY {label} status={response.status_code}")
            continue

        raise PageFetchError(f"HTTP {response.status_code}")

    raise PageFetchError("Request failed after one retry")


def fetch_page(url, page_number, run_stats):
    cache_file = cache_path_for_page(page_number)
    return fetch_html(
        url,
        cache_file,
        f"page={page_number}",
        run_stats
    )


def extract_book_links(html, page_url):
    soup = BeautifulSoup(html, "html.parser")

    book_links = []

    books = soup.select("article.product_pod h3 a")

    for book in books:
        relative_url = book.get("href")

        absolute_url = urljoin(
            page_url,
            relative_url
        )

        book_links.append(absolute_url)

    return book_links


def get_next_page(html, page_url):
    soup = BeautifulSoup(html, "html.parser")

    next_link = soup.select_one("li.next a")

    if next_link is None:
        return None

    relative_url = next_link.get("href")

    return urljoin(
        page_url,
        relative_url
    )


def discover_books(run_stats):
    current_url = START_URL

    all_book_urls = []
    source_pages = {}

    catalogue_pages = 0

    while current_url and catalogue_pages < 3:

        page_number = catalogue_pages + 1

        html = fetch_page(
            current_url,
            page_number,
            run_stats
        )

        catalogue_pages += 1

        book_urls = extract_book_links(
            html,
            current_url
        )

        all_book_urls.extend(book_urls)

        for book_url in book_urls:
            source_pages.setdefault(book_url, current_url)

        print(
            f"page={page_number} "
            f"books_found={len(book_urls)}"
        )

        current_url = get_next_page(
            html,
            current_url
        )

    unique_urls = list(dict.fromkeys(all_book_urls))

    print()
    print(f"catalogue_pages={catalogue_pages}")
    print(f"discovered={len(all_book_urls)}")
    print(f"unique_urls={len(unique_urls)}")

    return unique_urls, source_pages


def extract_raw_book(html, product_url, source_page):
    soup = BeautifulSoup(html, "html.parser")

    product = soup.select_one("div.product_main")

    title = product.select_one("h1").get_text(strip=True)
    price_text = product.select_one("p.price_color").get_text(strip=True)

    availability = product.select_one("p.instock.availability")
    availability_text = " ".join(availability.stripped_strings)

    rating = product.select_one("p.star-rating")
    rating_text = next(
        class_name
        for class_name in rating.get("class", [])
        if class_name != "star-rating"
    )

    description_heading = soup.select_one("#product_description")

    if description_heading is None:
        description = None
    else:
        description_element = description_heading.find_next_sibling("p")
        description = (
            description_element.get_text(strip=True)
            if description_element is not None
            else None
        )

    return {
        "title": title,
        "product_url": product_url,
        "price_text": price_text,
        "availability_text": availability_text,
        "rating_text": rating_text,
        "description": description,
        "source_page": source_page,
        "fetched_at": datetime.now(timezone.utc).isoformat()
    }


def record_failed_page(run_stats, book_url, reason):
    run_stats["failed_pages"] += 1
    run_stats["failures"].append({
        "url": book_url,
        "reason": reason
    })
    print(f"FAILED url={book_url} reason={reason}")


def extract_all_book_details(book_urls, source_pages, run_stats):
    raw_records = []

    for book_number, book_url in enumerate(book_urls, start=1):
        cache_file = cache_path_for_book(book_number)

        try:
            html = fetch_html(
                book_url,
                cache_file,
                f"book={book_number}",
                run_stats
            )

            record = extract_raw_book(
                html,
                book_url,
                source_pages[book_url]
            )
            raw_records.append(record)
        except Exception as error:
            record_failed_page(run_stats, book_url, str(error))
            continue

    if raw_records:
        print()
        print("sample_raw_record=")
        print(json.dumps(raw_records[0], indent=2, ensure_ascii=False))

    print(f"detail_pages={len(raw_records)}")

    return raw_records


def normalize_record(raw_record):
    price_text = raw_record["price_text"]

    if not price_text.startswith("£"):
        raise ValueError("price_text must start with £")

    normalized_record = raw_record.copy()
    normalized_record["price_gbp"] = float(price_text.removeprefix("£"))

    return normalized_record


def write_json(file_path, data):
    OUTPUT_DIR.mkdir(exist_ok=True)
    file_path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )


def validate_and_store(raw_records):
    valid_records = []
    errors = []
    seen_product_urls = set()

    for raw_record in raw_records:
        product_url = raw_record.get("product_url")

        if product_url in seen_product_urls:
            continue

        seen_product_urls.add(product_url)

        try:
            normalized_record = normalize_record(raw_record)
            validated_record = BookRecord.model_validate(normalized_record)
            valid_records.append(validated_record.model_dump())
        except (KeyError, TypeError, ValueError, ValidationError) as error:
            errors.append({
                "product_url": product_url,
                "record": raw_record,
                "reason": str(error)
            })

    write_json(BOOKS_FILE, valid_records)
    write_json(ERRORS_FILE, errors)

    print()
    print(f"valid_records={len(valid_records)}")
    print(f"invalid_records={len(errors)}")
    print(f"unique_records={len(valid_records)}")

    return valid_records, errors


def create_run_stats(failure_test):
    return {
        "start_time": datetime.now(timezone.utc).isoformat(),
        "duration_seconds": 0.0,
        "pages_fetched": 0,
        "cache_hits": 0,
        "valid_records": 0,
        "invalid_records": 0,
        "failed_pages": 0,
        "failure_test": failure_test,
        "failures": []
    }


def write_run_report(run_stats, start_clock):
    run_stats["duration_seconds"] = round(
        time.perf_counter() - start_clock,
        3
    )
    write_json(RUN_REPORT_FILE, run_stats)


def run_scraper(failure_test=False):
    start_clock = time.perf_counter()
    run_stats = create_run_stats(failure_test)

    try:
        book_urls, source_pages = discover_books(run_stats)

        if failure_test:
            book_urls.append(FAKE_BOOK_URL)
            source_pages[FAKE_BOOK_URL] = START_URL
            print(f"failure_test_url={FAKE_BOOK_URL}")

        raw_records = extract_all_book_details(
            book_urls,
            source_pages,
            run_stats
        )
        valid_records, errors = validate_and_store(raw_records)

        run_stats["valid_records"] = len(valid_records)
        run_stats["invalid_records"] = len(errors)
    finally:
        write_run_report(run_stats, start_clock)

    print(f"failed_pages={run_stats['failed_pages']}")

    return run_stats


if __name__ == "__main__":
    run_scraper(failure_test="--test-failure" in sys.argv[1:])
