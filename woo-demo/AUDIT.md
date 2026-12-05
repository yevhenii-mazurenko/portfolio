# UX / CRO audit of the Lumo Roastery store — and the fixes

A sample of how I audit an online store: walk the real purchase path as a customer
(desktop and 375 px mobile), note every point where a buyer can get a wrong order,
doubt the price or leave, rank the findings, then fix them in code.

The store is my own demo (see [README](README.md)), so the "before" state is the
first version of this repository and the "after" state is the current one.

## Findings

| # | Finding | Why it matters | Priority |
|---|---------|----------------|----------|
| 1 | **"Add to cart" in the product grid adds coffee as whole beans**, without asking. The grind select exists only on the product page. | The most expensive kind of UX bug: a wrong order. A customer who needs ground coffee for a French press gets beans, then a complaint or a return. | P1 |
| 2 | **Grind can't be changed in the cart.** The only way to fix it is to remove the item and start again. | Extra steps right before checkout = drop-off. | P1 |
| 3 | **No unit price.** The bag weight (250 g) is only printed on the product image. | In the EU, the price per unit of measure is required for goods sold by weight (Directive 98/6/EC). It also lets customers compare coffees fairly. | P1 |
| 4 | **The free-shipping bar says "Add 26,10 € more" but gives no way to do it.** The customer has to go back to the shop and guess. | The bar creates motivation but no action; a suggestion turns it into a bigger order. | P2 |
| 5 | Coupon field and "Apply coupon" button are as prominent as the main path in the cart. | Customers without a code leave to search for one. | P3 (not changed) |

## Fixes (all in [`plugin/lumo-tweaks/lumo-tweaks.php`](plugin/lumo-tweaks/lumo-tweaks.php), sections 5–8)

1. **"Choose grind" instead of "Add to cart" for coffee in the grid.**
   `woocommerce_loop_add_to_cart_link` sends the customer to the product page, where the grind is chosen. Equipment keeps the one-click button.
2. **Editable grind in the cart.** A select under each coffee in the cart (`woocommerce_after_cart_item_name`); "Update cart" saves the new grind into the cart session and it flows to checkout and the order as before.
3. **Unit price under every coffee price:** `250 g · 5,16 € / 100 g`, computed from the product weight and the displayed price, so sale prices are handled too (Brazil Cerrado: 9,40 € → 3,76 € / 100 g).
4. **"Complete your order" under the free-shipping bar:** the three in-stock products whose price is closest to the missing amount (for a 26,10 € gap: dripper 24 €, Kenya AA 16,50 €, mug 15 €), excluding items already in the cart.

## How it was checked

All four fixes were tested in the live WordPress Playground build:
grid button → product page → add to cart → cart shows the select → change to Espresso →
"Update cart" → the page reloads with "Cart updated" and Espresso kept;
suggestions update with the cart total; unit prices are correct for regular and sale prices.

## What a client audit adds

For a real store I'd also use the data you already have — GA4 funnel (product → cart →
checkout → purchase), search queries with no results, top exit pages — and deliver a
report with screenshots, priorities and mockups, plus the fixes if you want me to
implement them.
