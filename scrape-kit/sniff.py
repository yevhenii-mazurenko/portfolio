#!/usr/bin/env python3
"""Quick look at a site before quoting a parsing job.

    python sniff.py https://example.com/catalog

Answers the questions that decide price and time:
  - does the page answer a plain request (no JS), or is it blocked / behind Cloudflare?
  - what does robots.txt say about this path?
  - is the data already structured: JSON-LD, __NEXT_DATA__/__NUXT__, embedded JSON?
  - which repeating blocks look like list items (cards), and how many links go to detail pages?
  - is there pagination (?page=, /page/2, rel=next)?
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def robots_ok(url: str) -> str:
    p = urlparse(url)
    rp = RobotFileParser(f"{p.scheme}://{p.netloc}/robots.txt")
    try:
        rp.read()
    except Exception as e:  # noqa: BLE001
        return f"robots.txt not readable ({e.__class__.__name__})"
    return "allowed" if rp.can_fetch("*", url) else "DISALLOWED for all bots: discuss with the client"


def main(url: str) -> None:
    print(f"URL: {url}")
    print(f"robots.txt: {robots_ok(url)}")
    try:
        r = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "ru,en;q=0.8"}, timeout=20)
    except requests.RequestException as e:
        print(f"Request failed: {e}")
        return
    print(f"HTTP {r.status_code}, {len(r.content)//1024} KB, server={r.headers.get('server', '?')}")
    low = r.text.lower()
    if r.status_code in (403, 429, 503) or "cf-chl" in low or "just a moment" in low:
        print("⚠ Looks like bot protection (Cloudflare / rate limit). Plain requests will not work: needs a browser (Playwright) "
              "or an API / export arranged with the client. CAPTCHAs are not bypassed.")
    soup = BeautifulSoup(r.text, "html.parser")
    print(f"<title>: {soup.title.get_text(strip=True)[:100] if soup.title else '-'}")

    # structured data
    ld = soup.find_all("script", type="application/ld+json")
    types = Counter()
    for s in ld:
        try:
            data = json.loads(s.string or "")
        except json.JSONDecodeError:
            continue
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict):
                t = item.get("@type")
                types[str(t)] += 1
                if "@graph" in item:
                    for g in item["@graph"]:
                        types[str(g.get("@type"))] += 1
    print(f"JSON-LD: {dict(types) if types else 'none'}")
    for marker in ("__NEXT_DATA__", "__NUXT__", "window.__INITIAL_STATE__", "window.__APOLLO_STATE__"):
        if marker in r.text:
            print(f"Embedded JSON: {marker}: data can be read from it instead of parsing markup")

    # text volume: little text + many scripts = page is built by JS
    text_len = len(soup.get_text(" ", strip=True))
    scripts = len(soup.find_all("script"))
    print(f"Visible text: {text_len} chars, scripts: {scripts}")
    if text_len < 300 or (text_len < 800 and scripts > 10):
        print("⚠ Little text and many scripts: content is probably rendered by JS. Look for the XHR/API in the Network tab "
              "or use Playwright.")

    # repeating blocks = cards
    sig = Counter()
    for el in soup.find_all(["div", "li", "article", "tr"]):
        cls = " ".join(el.get("class", [])[:2])
        if cls and el.find("a", href=True):
            sig[f"{el.name}.{cls}"] += 1
    print("Repeating blocks with links (item card candidates):")
    for k, n in sig.most_common(6):
        if n >= 4:
            print(f"  {n:>4} × {k}")

    host = urlparse(url).netloc
    links = [urljoin(url, a["href"]) for a in soup.find_all("a", href=True)]
    internal = [u for u in links if urlparse(u).netloc == host]
    pat = Counter(re.sub(r"\d+", "N", urlparse(u).path.rstrip("/").rsplit("/", 1)[0] + "/") for u in internal)
    print("Most common internal link patterns:")
    for k, n in pat.most_common(5):
        print(f"  {n:>4} × {k}")

    nxt = (soup.find("a", rel="next") or soup.find("link", rel="next")
           or soup.select_one(".next a, a.next, li.next a, [class*=pagination] a[aria-label*=ext]"))
    pages = [u for u in internal if re.search(r"[?&](page|p|pg)=\d+|/page/\d+|[-_/]page[-_]?\d+", u, re.I)]
    found = []
    if nxt and nxt.get("href"):
        found.append(f"next → {urljoin(url, nxt['href'])}")
    if pages:
        found.append(f"page links: {len(set(pages))}")
    print("Pagination: " + ("; ".join(found) if found else "not found (maybe a JS 'load more')"))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
