from pathlib import Path
import requests

URL = "https://books.toscrape.com/catalogue/page-1.html"

CACHE_DIR = Path("cache")
CACHE_FILE = CACHE_DIR / "catalogue-page-1.html"

HEADERS = {
    "User-Agent": "FlyRankInternship-A9/1.0"
}

TIMEOUT = 10


def get_page():
    CACHE_DIR.mkdir(exist_ok=True)

    # If we already downloaded the page, use the local copy
    if CACHE_FILE.exists():
        html = CACHE_FILE.read_text(encoding="utf-8")

        print("CACHE HIT")
        print(f"response_size={len(html.encode('utf-8'))} bytes")

        return html

    print("FETCH")

    response = requests.get(
        URL,
        headers=HEADERS,
        timeout=TIMEOUT
    )

    # Only successful HTTP responses should be parsed
    if response.status_code != 200:
        raise Exception(
            f"Failed to fetch page. Status code: {response.status_code}"
        )

    html = response.text

    CACHE_FILE.write_text(
        html,
        encoding="utf-8"
    )

    print(f"status={response.status_code}")
    print(f"response_size={len(response.content)} bytes")

    return html


if __name__ == "__main__":
    get_page()