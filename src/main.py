from pathlib import Path
from urllib.parse import urljoin
import time
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://books.toscrape.com/"
START_URL = "https://books.toscrape.com/catalogue/page-1.html"

CACHE_DIR = Path("cache")

HEADERS = {
    "User-Agent": "FlyRankInternship-A9/1.0 (+https://github.com/shaikinzamam/polite-scraper)"
}

TIMEOUT = 10
DELAY = 0.5


def cache_path_for_page(page_number):
    return CACHE_DIR / f"catalogue-page-{page_number}.html"


def fetch_page(url, page_number):
    CACHE_DIR.mkdir(exist_ok=True)

    cache_file = cache_path_for_page(page_number)

    if cache_file.exists():
        html = cache_file.read_text(encoding="utf-8")

        print(f"CACHE HIT page={page_number}")
        return html

    print(f"FETCH page={page_number}")

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=TIMEOUT
    )

    if response.status_code != 200:
        raise Exception(
            f"Failed to fetch {url}. Status: {response.status_code}"
        )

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

    return unique_urls


if __name__ == "__main__":
    discover_books()
