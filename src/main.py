from datetime import datetime, timezone
import json
from pathlib import Path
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

HEADERS = {
    "User-Agent": "FlyRankInternship-A9/1.0 (+https://github.com/shaikinzamam/polite-scraper)"
}

TIMEOUT = 10
DELAY = 0.5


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


def fetch_html(url, cache_file, label):
    CACHE_DIR.mkdir(exist_ok=True)

    if cache_file.exists():
        html = cache_file.read_text(encoding="utf-8")

        print(f"CACHE HIT {label}")
        return html

    print(f"FETCH {label}")

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=TIMEOUT
    )

    if response.status_code != 200:
        raise Exception(
            f"Failed to fetch {url}. Status: {response.status_code}"
        )

    response.encoding = "utf-8"
    html = response.text

    cache_file.write_text(
        html,
        encoding="utf-8"
    )

    print(f"status={response.status_code}")
    print(f"response_size={len(response.content)} bytes")

    # Be polite before making another real request
    time.sleep(DELAY)

    return html


def fetch_page(url, page_number):
    cache_file = cache_path_for_page(page_number)
    return fetch_html(url, cache_file, f"page={page_number}")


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


def discover_books():
    current_url = START_URL

    all_book_urls = []
    source_pages = {}

    catalogue_pages = 0

    while current_url and catalogue_pages < 3:

        page_number = catalogue_pages + 1

        html = fetch_page(
            current_url,
            page_number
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


def extract_all_book_details(book_urls, source_pages):
    raw_records = []

    for book_number, book_url in enumerate(book_urls, start=1):
        cache_file = cache_path_for_book(book_number)
        html = fetch_html(
            book_url,
            cache_file,
            f"book={book_number}"
        )

        record = extract_raw_book(
            html,
            book_url,
            source_pages[book_url]
        )
        raw_records.append(record)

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


if __name__ == "__main__":
    book_urls, source_pages = discover_books()
    raw_records = extract_all_book_details(book_urls, source_pages)
    validate_and_store(raw_records)
