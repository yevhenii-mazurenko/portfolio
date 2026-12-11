# scrape-kit: quote a scraping job in 2 minutes, deliver it in an hour

Two small tools I use for "collect data from this site into Excel" jobs.

## 1. `sniff.py`: look at the site before quoting

```
python sniff.py https://quotes.toscrape.com/js/
```

It answers the questions that decide the price:
- Does a plain request work, or is there bot protection (Cloudflare, rate limits)?
- What does `robots.txt` say about this path?
- Is the data already structured (JSON-LD, `__NEXT_DATA__`, `__NUXT__`)? If so, there is no markup to parse.
- Is the page rendered by JavaScript? Then the next step is to look for the site's own JSON API.
- Which repeating blocks look like item cards, and how does pagination work?

## 2. `scrape.py`: one scraper, a JSON config per site

A new site needs a new config, not new code.

```
python scrape.py configs/books.json --test   # 1 page, 5 items: a sample for the client to approve
python scrape.py configs/books.json          # full run → books.xlsx
```

```json
{
  "start_url": "https://books.toscrape.com/catalogue/page-1.html",
  "item": "article.product_pod",
  "fields": {
    "title": "h3 a@title",
    "price": "p.price_color|number",
    "url":   "h3 a@href"
  },
  "next": "li.next a",
  "detail": { "url_field": "url", "fields": { "upc": "table.table tr:nth-of-type(1) td" } },
  "output": "books.xlsx"
}
```

- **Selectors:** `css` → text, `css@attr` → attribute (links made absolute), `|number` → `"£51.77"` becomes `51.77`, `"1 234,50 zł"` becomes `1234.5`.
- **Pagination:** a "next" link, or `"page_param": "page"` for `?page=N`.
- **Detail pages:** fetched in parallel, each unique URL only once (100 quotes by 50 authors = 50 requests).
- **Politeness:** a delay between requests, retries with back-off on 429/5xx, a `robots.txt` warning.
- **Output:** Excel with a styled header, frozen top row and auto-filter, or CSV (UTF-8 with BOM, opens in Excel). Duplicates are removed.
- **Self-check:** at the end it prints empty values per column, so a broken selector shows up at once.

## Tested on
| Config | Site | Result |
|---|---|---|
| [`configs/books.json`](configs/books.json) | books.toscrape.com | 60 products from 3 pages, with category, UPC, stock and image from each product page, about 20 s |
| [`configs/quotes.json`](configs/quotes.json) | quotes.toscrape.com | 100 quotes from 10 pages, with each author's birth date and place (50 author pages) |

Both are sandbox sites made for scraping practice.

## What I don't do
Bypass CAPTCHAs or logins, or collect personal data (emails, phone numbers, profiles). If `robots.txt` disallows a path, I agree that with the client first.

```
pip install requests beautifulsoup4 openpyxl
```
