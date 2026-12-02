# Product Catalog Scraper → Excel

Collects a full product catalog from an e-commerce site and delivers a clean, filterable Excel report.

**Demo target:** [books.toscrape.com](https://books.toscrape.com), a sandbox store built for scraping practice. 1,000 products across 50 pages.

## What it does
- Walks through every catalog page (pagination handled automatically)
- Opens each product page in parallel and pulls title, category, price, rating, stock count, UPC and URL
- Retries failed requests and pauses politely between pages
- Saves to `books.xlsx`:
  - **Products** sheet: styled header, frozen top row, auto-filter
  - **Summary by category** sheet: product count, average price, average rating and total stock

## Run
```bash
pip install requests beautifulsoup4 openpyxl
python scraper.py                 # full catalog
python scraper.py --max-pages 3   # quick test
```

## Adapting to your site
Only the CSS selectors in `list_product_urls()` and `parse_product()` change. Output can also go to CSV, Google Sheets or a database, and the script can run on a schedule (e.g. daily price monitoring).
