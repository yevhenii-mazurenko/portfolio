#!/usr/bin/env python3
"""Config-driven scraper: list pages → (optional) detail pages → Excel/CSV.

    python scrape.py config.json            # full run
    python scrape.py config.json --test     # 1 list page, 5 items: a sample for the client

A new site = a new JSON config, no code changes. See configs/books.json.

Config keys:
  start_url    first list page
  item         CSS selector of one card on the list page
  fields       {"name": "selector"}; selector forms:
                 "h3 a"          -> text of the element
                 "h3 a@href"     -> attribute (links are made absolute)
                 "@data-id"      -> attribute of the card itself
                 add "|number" to keep only the number: "p.price|number" ("£51.77" -> 51.77)
  next         CSS of the "next page" link (or use page_param)
  page_param   e.g. "page" -> start_url?page=2, 3, ... until a page has no items
  max_pages    safety limit (default 50)
  detail       optional {"url_field": "url", "fields": {...}} — opens each item's page
  delay        seconds between requests (default 1.0); be polite
  workers      parallel detail requests (default 4)
  output       out.xlsx or out.csv
  dedupe_by    field name used to drop duplicates (default: url field if present)
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
NUM = re.compile(r"-?\d[\d\s.,]*")

session = requests.Session()
session.headers.update({"User-Agent": UA, "Accept-Language": "ru,en;q=0.8"})


def get(url: str, delay: float, tries: int = 3) -> BeautifulSoup:
    for attempt in range(1, tries + 1):
        try:
            r = session.get(url, timeout=30)
            if r.status_code in (429, 500, 502, 503):
                raise requests.HTTPError(f"HTTP {r.status_code}")
            r.raise_for_status()
            if not r.encoding or r.encoding.lower() == "iso-8859-1":
                r.encoding = r.apparent_encoding
            time.sleep(delay)
            return BeautifulSoup(r.text, "html.parser")
        except requests.RequestException as e:
            if attempt == tries:
                raise
            wait = delay * 3 * attempt
            print(f"  retry {attempt}/{tries - 1} in {wait:.0f}s: {url} ({e})", file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError("unreachable")


def to_number(s: str):
    m = NUM.search(s or "")
    if not m:
        return None
    n = m.group(0).replace(" ", "").replace(" ", "")
    if "," in n and "." in n:  # 1.234,56 or 1,234.56
        n = n.replace(".", "").replace(",", ".") if n.rfind(",") > n.rfind(".") else n.replace(",", "")
    elif "," in n:
        n = n.replace(",", ".") if len(n.split(",")[-1]) <= 2 else n.replace(",", "")
    try:
        f = float(n)
        return int(f) if f.is_integer() else f
    except ValueError:
        return None


def extract(node, spec: str, base: str):
    spec, _, post = spec.partition("|")
    css, _, attr = spec.partition("@")
    el = node.select_one(css) if css.strip() else node
    if el is None:
        return None
    if attr:
        val = el.get(attr)
        if isinstance(val, list):
            val = " ".join(val)
        if val and attr in ("href", "src", "data-src"):
            val = urljoin(base, val)
    else:
        val = " ".join(el.get_text(" ", strip=True).split())
    if post.strip() == "number":
        return to_number(val)
    return val


def with_page(url: str, param: str, n: int) -> str:
    p = urlparse(url)
    q = dict(parse_qsl(p.query))
    q[param] = str(n)
    return urlunparse(p._replace(query=urlencode(q)))


def list_pages(cfg, test: bool):
    url, n = cfg["start_url"], 1
    max_pages = 1 if test else cfg.get("max_pages", 50)
    while url and n <= max_pages:
        soup = get(url, cfg.get("delay", 1.0))
        items = soup.select(cfg["item"])
        print(f"page {n}: {len(items)} items  {url}")
        if not items:
            return
        yield url, items
        n += 1
        if cfg.get("next"):
            nxt = soup.select_one(cfg["next"])
            url = urljoin(url, nxt["href"]) if nxt and nxt.get("href") else None
        elif cfg.get("page_param"):
            url = with_page(cfg["start_url"], cfg["page_param"], n)
        else:
            url = None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("--test", action="store_true", help="1 page, 5 items: a sample for the client")
    args = ap.parse_args()
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))

    p = urlparse(cfg["start_url"])
    rp = RobotFileParser(f"{p.scheme}://{p.netloc}/robots.txt")
    try:
        rp.read()
        if not rp.can_fetch("*", cfg["start_url"]):
            print("⚠ robots.txt disallows this path. Agree with the client before a full run.",
                  file=sys.stderr)
    except Exception:  # noqa: BLE001
        pass

    rows = []
    for base, items in list_pages(cfg, args.test):
        for it in items[:5] if args.test else items:
            rows.append({k: extract(it, s, base) for k, s in cfg["fields"].items()})

    det = cfg.get("detail")
    if det:
        uf = det["url_field"]

        # each detail URL is fetched once, even if many rows point to it (e.g. the same author)
        urls = list(dict.fromkeys(r[uf] for r in rows if r.get(uf)))

        def fetch(u):
            try:
                soup = get(u, cfg.get("delay", 1.0))
                return u, {k: extract(soup, s, u) for k, s in det["fields"].items()}
            except requests.RequestException as e:
                return u, {"_error": str(e)}

        cache = {}
        with ThreadPoolExecutor(max_workers=cfg.get("workers", 4)) as ex:
            for i, (u, data) in enumerate(ex.map(fetch, urls), 1):
                cache[u] = data
                if i % 50 == 0 or i == len(urls):
                    print(f"  detail pages: {i}/{len(urls)}")
        for r in rows:
            r.update(cache.get(r.get(uf), {}))

    key = cfg.get("dedupe_by") or ("url" if rows and "url" in rows[0] else None)
    if key:
        seen, uniq = set(), []
        for r in rows:
            if r.get(key) in seen:
                continue
            seen.add(r.get(key))
            uniq.append(r)
        if len(uniq) < len(rows):
            print(f"duplicates removed: {len(rows) - len(uniq)}")
        rows = uniq

    cols = list(dict.fromkeys(k for r in rows for k in r))
    out = Path(cfg.get("output", "out.xlsx"))
    if args.test:
        out = out.with_name(out.stem + "-sample" + out.suffix)
    if out.suffix.lower() == ".csv":
        with out.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
    else:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        from openpyxl.utils import get_column_letter

        wb = Workbook()
        ws = wb.active
        ws.title = "data"
        ws.append(cols)
        for r in rows:
            ws.append([r.get(c) for c in cols])
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="2F5597")
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for i, c in enumerate(cols, 1):
            width = max([len(str(c))] + [len(str(r.get(c) or "")) for r in rows[:200]])
            ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 8), 60)
        wb.save(out)

    empty = {c: sum(1 for r in rows if r.get(c) in (None, "")) for c in cols}
    print(f"\nDone: {len(rows)} rows → {out}")
    gaps = {c: n for c, n in empty.items() if n}
    if gaps:
        print("Empty values per column (check the selectors):", gaps)


if __name__ == "__main__":
    main()
