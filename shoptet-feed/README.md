# shoptet-feed: product data → Shoptet XML

Converts a product export (CSV, XLSX or flat XML, for example a Base.com / BaseLinker or supplier feed) into a **Shoptet XML feed** (`SHOP/SHOPITEM`, supplier schema v10) and validates the result against Shoptet's official RELAX NG schema.

Built for Czech/Slovak e-shops moving their catalog into Shoptet: manual import (*Produkty → Import*) or automated import from a feed URL.

## What it does
- **Reads** CSV (UTF-8 or CP1250; `,` `;` or Tab), XLSX and flat XML. Column names are detected automatically in English and Czech (`sku`/`Kód`, `name`/`Název`, `Cena s DPH`, `sklad`, `kategorie`, `image_1…N` …). A `--map mapping.json` overrides the detection.
- **Cleans descriptions**: strips inline styles, scripts, `div`/`span` soup and empty tags, and keeps only `p`, `br`, lists, `strong`/`em`, `h2`–`h4`. `--html text` removes HTML completely.
- **Categories**: `A / B`, `A | B` and `A » B` become Shoptet's `A > B`. The first category is used as `DEFAULT_CATEGORY`.
- **Images**: up to 8 per product (`--max-images`). Duplicates and invalid URLs are removed.
- **Prices**: `1 299,00 Kč`, `1.299,00` and `1,299.00` all become `1299.00`. VAT defaults to 21 % and currency to CZK.
- **Variants**: rows sharing a `parent_sku` become one product with `VARIANTS`. Parameters come from `Barva:červená|Velikost:M`, and the variant photo goes to `IMAGE_REF`.
- **Report**, in Czech for the shop owner: products without a price, category or images; duplicate codes; trimmed values.
- **Validation** against `products-supplier-v10.rng`, downloaded from shoptet.cz on first run (the schemas are not redistributed here).

## Run
```
pip install lxml openpyxl
python to_shoptet.py demo/demo-input.xml -o demo/shoptet-demo.xml
```
See [`demo/report.txt`](demo/report.txt) for the output: 3 products, one with 2 variants, 10 images trimmed to 8, one deliberately broken product reported, and the feed passing schema validation.

All products in the demo are fictional (`example.com` images).
