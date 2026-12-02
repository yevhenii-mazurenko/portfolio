"""Product catalog scraper -> Excel.

Demo target: https://books.toscrape.com (a sandbox site made for scraping practice).
Collects every product across all pages: title, category, price, rating,
stock, UPC, URL — and saves a formatted Excel file with a summary sheet.

Usage:
    python scraper.py                      # all 1000 books
    python scraper.py --max-pages 3        # quick test
    python scraper.py --out books.xlsx --delay 0.5
"""
import argparse
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

BASE = "https://books.toscrape.com/"
RATING = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}
HEADERS = {"User-Agent": "Mozilla/5.0 (portfolio scraper demo)"}


def get(session: requests.Session, url: str, retries: int = 3) -> BeautifulSoup:
    for attempt in range(1, retries + 1):
        try:
            r = session.get(url, timeout=20)
            r.raise_for_status()
            r.encoding = "utf-8"
            return BeautifulSoup(r.text, "html.parser")
        except requests.RequestException as e:
            if attempt == retries:
                raise
            print(f"  retry {attempt} for {url}: {e}", file=sys.stderr)
            time.sleep(2 * attempt)


def list_product_urls(session, max_pages, delay):
    url, page, urls = urljoin(BASE, "catalogue/page-1.html"), 0, []
    while url and (max_pages is None or page < max_pages):
        page += 1
        soup = get(session, url)
        for a in soup.select("article.product_pod h3 a"):
            urls.append(urljoin(url, a["href"]))
        nxt = soup.select_one("li.next a")
        url = urljoin(url, nxt["href"]) if nxt else None
        print(f"page {page}: {len(urls)} products so far", file=sys.stderr)
        time.sleep(delay)
    return urls


def parse_product(session, url):
    soup = get(session, url)
    table = {th.text.strip(): td.text.strip() for th, td in
             zip(soup.select("table.table th"), soup.select("table.table td"))}
    stock = re.search(r"\d+", table.get("Availability", ""))
    rating_cls = soup.select_one("p.star-rating")["class"]
    return {
        "Title": soup.select_one("div.product_main h1").text.strip(),
        "Category": soup.select("ul.breadcrumb li a")[-1].text.strip(),
        "Price (GBP)": float(re.sub(r"[^\d.]", "", table.get("Price (incl. tax)", "0"))),
        "Rating": next((RATING[c] for c in rating_cls if c in RATING), None),
        "In stock": int(stock.group()) if stock else 0,
        "UPC": table.get("UPC", ""),
        "URL": url,
    }


def save_excel(rows, path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Products"
    cols = list(rows[0].keys())
    ws.append(cols)
    for r in rows:
        ws.append([r[c] for c in cols])
    head = PatternFill("solid", fgColor="1F4E78")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = head
    widths = {"Title": 60, "Category": 20, "URL": 70}
    for i, c in enumerate(cols, 1):
        ws.column_dimensions[get_column_letter(i)].width = widths.get(c, 13)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    # summary sheet: count / avg price / avg rating per category
    s = wb.create_sheet("Summary by category")
    s.append(["Category", "Products", "Avg price (GBP)", "Avg rating", "Total stock"])
    by_cat = {}
    for r in rows:
        by_cat.setdefault(r["Category"], []).append(r)
    for cat, items in sorted(by_cat.items(), key=lambda kv: -len(kv[1])):
        s.append([cat, len(items),
                  round(sum(i["Price (GBP)"] for i in items) / len(items), 2),
                  round(sum(i["Rating"] or 0 for i in items) / len(items), 2),
                  sum(i["In stock"] for i in items)])
    for cell in s[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = head
    s.column_dimensions["A"].width = 24
    for col in "BCDE":
        s.column_dimensions[col].width = 16
    wb.save(path)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--max-pages", type=int, default=None)
    p.add_argument("--out", default="books.xlsx")
    p.add_argument("--delay", type=float, default=0.2, help="pause between list pages, seconds")
    p.add_argument("--workers", type=int, default=4, help="parallel product page requests")
    a = p.parse_args()

    session = requests.Session()
    session.headers.update(HEADERS)
    t0 = time.time()
    urls = list_product_urls(session, a.max_pages, a.delay)
    with ThreadPoolExecutor(a.workers) as ex:
        rows = list(ex.map(lambda u: parse_product(session, u), urls))
    save_excel(rows, a.out)
    print(f"Saved {len(rows)} products to {a.out} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
