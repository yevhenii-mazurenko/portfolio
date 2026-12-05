# Lumo Roastery — WooCommerce demo store

A fictional specialty-coffee shop for Slovakia & Czechia, built as a portfolio piece.
It runs entirely in the browser via WordPress Playground: one link boots WordPress,
WooCommerce, the theme, the custom plugin and the catalog. No hosting is needed.

**Live demo:** open the link in `dist/demo-url.txt`. The first load takes ~30–60 s.

## What it shows

| Area | Details |
|---|---|
| Theme | Storefront child theme (`theme/lumo-child`): branded colors, a hero banner on the shop front page, card-style product grid, full-width layout, demo notice in the footer |
| Custom plugin | `plugin/lumo-tweaks` — written from scratch with WooCommerce hooks |
| • Grind option | Select on coffee product pages → stored in the cart item → shown in cart/checkout → saved to the order line item |
| • Free-shipping bar | Progress bar on cart and checkout: "Add 26,10 € more for free shipping" |
| • Badges | "Bestseller" / "New" badges driven by product tags |
| • Dispatch countdown | "Order within 2h 40m and we ship today" (Europe/Bratislava time, weekdays, 14:00 cutoff) |
| Audit fixes | See [AUDIT.md](AUDIT.md): "Choose grind" in the grid (no silent whole-bean orders), grind editable in the cart, EU unit price (€ / 100 g), "Complete your order" suggestions under the free-shipping bar |
| Store setup | `setup.php`: EUR prices, SK/CZ selling countries, shipping zone (flat 3,90 € + free from 39 €), cash on delivery and bank transfer, classic cart/checkout |
| Catalog | 12 products in 3 categories with SKU, stock, weight, sale price and generated SVG images |
| Import file | `dist/products.csv` uses WooCommerce's native CSV format (Products → Import), ready for a real store |

## Build

```
python build.py
```

This produces `dist/blueprint.json`, `dist/demo-url.txt`, `dist/products.csv` and `dist/images/*.svg`.

## Files

```
build.py                       catalog data + blueprint / CSV generator
setup.php                      one-shot store configuration (runs inside Playground)
theme/lumo-child/              child theme (style.css, functions.php)
plugin/lumo-tweaks/            custom WooCommerce features
dist/                          build output
```

All products, prices and the brand are fictional. Nothing is for sale.
