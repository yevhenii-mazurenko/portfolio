"""Builds the Lumo Roastery WooCommerce demo.

Outputs (in ./dist):
  products.csv     - catalog in WooCommerce's CSV import format
  blueprint.json   - WordPress Playground blueprint (WooCommerce + Storefront + child theme + plugin + products)
  demo-url.txt     - one link that boots the whole store in the browser, no hosting needed

Usage: python build.py
"""
import base64
import csv
import json
from pathlib import Path

ROOT = Path(__file__).parent
DIST = ROOT / "dist"
WP = "/wordpress"

PRODUCTS = [
    # coffee
    dict(name="Ethiopia Yirgacheffe", slug="ethiopia-yirgacheffe", category="coffee-beans", price="14.90",
         color="#d9a441", origin="Ethiopia", notes="Jasmine, bergamot, lemon", tags=["bestseller"], featured=True),
    dict(name="Colombia Huila", slug="colombia-huila", category="coffee-beans", price="12.90",
         color="#b5523b", origin="Colombia", notes="Red apple, caramel, cocoa", tags=["bestseller"]),
    dict(name="Kenya AA Nyeri", slug="kenya-aa-nyeri", category="coffee-beans", price="16.50",
         color="#8e3b5a", origin="Kenya", notes="Blackcurrant, grapefruit, cane sugar", tags=["new"]),
    dict(name="Brazil Cerrado", slug="brazil-cerrado", category="coffee-beans", price="10.90", sale_price="9.40",
         color="#6b4a2b", origin="Brazil", notes="Hazelnut, milk chocolate"),
    dict(name="Guatemala Antigua", slug="guatemala-antigua", category="coffee-beans", price="13.50",
         color="#3f7d58", origin="Guatemala", notes="Brown sugar, orange, almond"),
    dict(name="House Espresso Blend", slug="house-espresso-blend", category="coffee-beans", price="11.90",
         color="#2b1d14", origin="Brazil & Ethiopia", notes="Dark chocolate, cherry, long finish", tags=["bestseller"]),
    dict(name="Decaf Colombia", slug="decaf-colombia", category="coffee-beans", price="12.50",
         color="#5d7a8c", origin="Colombia (sugarcane decaf)", notes="Toffee, red berries"),
    # gear
    dict(name="Ceramic Pour-Over Dripper", slug="ceramic-pour-over-dripper", category="brewing-gear", price="24.00",
         color="#c8813a", icon="dripper"),
    dict(name="Gooseneck Kettle 0.9 L", slug="gooseneck-kettle", category="brewing-gear", price="39.00",
         color="#55606b", icon="kettle", tags=["new"]),
    dict(name="Hand Burr Grinder", slug="hand-burr-grinder", category="brewing-gear", price="49.00",
         color="#7a5c43", icon="grinder"),
    # accessories
    dict(name="Lumo Stoneware Mug", slug="lumo-stoneware-mug", category="accessories", price="15.00",
         color="#e0c9a6", icon="mug"),
    dict(name="Paper Filters (100 pcs)", slug="paper-filters", category="accessories", price="5.90",
         color="#f2e8d8", icon="filters"),
]

COFFEE_DESC = ("<p>Single-batch roasted in small lots and shipped within 48 hours of roasting. "
               "Choose your grind on the product page, or get whole beans for the freshest cup.</p>"
               "<ul><li><strong>Origin:</strong> {origin}</li><li><strong>Tasting notes:</strong> {notes}</li>"
               "<li><strong>Weight:</strong> 250 g</li></ul>")
GEAR_DESC = "<p>Hand-picked brewing equipment that we use in our own tasting room. Demo product.</p>"


def svg_bag(p):
    """A simple coffee bag illustration with the product name on the label."""
    name = p["name"]
    lines = name.split(" ", 1) if len(name) > 14 else [name]
    text = "".join(
        f'<text x="400" y="{430 + i * 52}" font-size="44" font-weight="700" text-anchor="middle" fill="#2b1d14">{t}</text>'
        for i, t in enumerate(lines))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 800" width="800" height="800">
<rect width="800" height="800" fill="#f7f1e8"/>
<circle cx="400" cy="420" r="330" fill="{p["color"]}" opacity=".18"/>
<path d="M250 170 L550 170 L590 680 Q590 700 570 700 L230 700 Q210 700 210 680 Z" fill="{p["color"]}"/>
<rect x="250" y="140" width="300" height="50" rx="8" fill="#2b1d14"/>
<rect x="270" y="330" width="260" height="230" rx="16" fill="#fffaf2"/>
<text x="400" y="380" font-size="26" letter-spacing="6" text-anchor="middle" fill="#c8813a" font-family="Arial">LUMO</text>
{text.replace('<text', '<text font-family="Arial"')}
<text x="400" y="640" font-size="24" text-anchor="middle" fill="#fffaf2" font-family="Arial">250 g &#183; specialty coffee</text>
</svg>'''


ICONS = {
    "dripper": '<path d="M260 300 L540 300 L450 520 L350 520 Z" fill="{c}"/><rect x="300" y="520" width="200" height="30" rx="10" fill="{c}"/><rect x="230" y="560" width="340" height="40" rx="12" fill="#2b1d14"/>',
    "kettle": '<rect x="270" y="330" width="260" height="280" rx="40" fill="{c}"/><path d="M530 400 Q640 380 650 250" stroke="{c}" stroke-width="28" fill="none" stroke-linecap="round"/><rect x="330" y="290" width="140" height="50" rx="20" fill="#2b1d14"/>',
    "grinder": '<rect x="320" y="330" width="160" height="300" rx="30" fill="{c}"/><rect x="300" y="290" width="200" height="50" rx="16" fill="#2b1d14"/><path d="M400 290 L400 200 L540 200" stroke="#2b1d14" stroke-width="18" fill="none"/><circle cx="550" cy="200" r="24" fill="#c8813a"/>',
    "mug": '<rect x="270" y="320" width="230" height="280" rx="30" fill="{c}"/><path d="M500 380 Q590 380 590 460 Q590 540 500 540" stroke="{c}" stroke-width="34" fill="none"/><path d="M330 290 Q350 250 330 210 M390 290 Q410 250 390 210 M450 290 Q470 250 450 210" stroke="#c8813a" stroke-width="10" fill="none" stroke-linecap="round"/>',
    "filters": '<path d="M280 280 L520 280 L460 560 L340 560 Z" fill="{c}" stroke="#c8b08f" stroke-width="6"/><path d="M300 310 L500 310 L445 540 L355 540 Z" fill="#fffaf2" stroke="#c8b08f" stroke-width="4"/>',
}


def svg_gear(p):
    icon = ICONS[p["icon"]].replace("{c}", p["color"])
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 800" width="800" height="800">
<rect width="800" height="800" fill="#f7f1e8"/>
<circle cx="400" cy="430" r="300" fill="#c8813a" opacity=".12"/>
{icon}
<text x="400" y="700" font-size="34" font-weight="700" text-anchor="middle" fill="#2b1d14" font-family="Arial">{p["name"]}</text>
</svg>'''


def enrich(products):
    out = []
    for i, p in enumerate(products, 1):
        p = dict(p)
        p["sku"] = f"LUMO-{i:03d}"
        p["stock"] = 25 + (i * 7) % 40
        if p["category"] == "coffee-beans":
            p["short"] = f"{p['origin']}. Tasting notes: {p['notes']}."
            p["description"] = COFFEE_DESC.format(**p)
            p["weight"] = "0.25"
            p["svg"] = svg_bag(p)
        else:
            p["short"] = "Demo brewing equipment."
            p["description"] = GEAR_DESC
            p["weight"] = "0.6"
            p["svg"] = svg_gear(p)
        p.setdefault("tags", [])
        out.append(p)
    return out


def write_csv(products, path):
    """WooCommerce product CSV importer format (Products > Import)."""
    cats = {"coffee-beans": "Coffee beans", "brewing-gear": "Brewing gear", "accessories": "Accessories"}
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Type", "SKU", "Name", "Published", "Is featured?", "Short description", "Description",
                    "In stock?", "Stock", "Weight (kg)", "Sale price", "Regular price", "Categories", "Tags"])
        for p in products:
            w.writerow(["simple", p["sku"], p["name"], 1, int(bool(p.get("featured"))), p["short"], p["description"],
                        1, p["stock"], p["weight"], p.get("sale_price", ""), p["price"], cats[p["category"]],
                        ", ".join(p["tags"])])


def build_blueprint(products):
    steps = [
        {"step": "installPlugin", "pluginData": {"resource": "wordpress.org/plugins", "slug": "woocommerce"},
         "options": {"activate": True}},
        {"step": "installTheme", "themeData": {"resource": "wordpress.org/themes", "slug": "storefront"},
         "options": {"activate": False}},
    ]

    def write(path, data):
        steps.append({"step": "writeFile", "path": path, "data": data})

    for folder, target in (("theme/lumo-child", "themes/lumo-child"), ("plugin/lumo-tweaks", "plugins/lumo-tweaks")):
        steps.append({"step": "mkdir", "path": f"{WP}/wp-content/{target}"})
        for f in sorted((ROOT / folder).iterdir()):
            write(f"{WP}/wp-content/{target}/{f.name}", f.read_text(encoding="utf-8"))

    steps.append({"step": "mkdir", "path": f"{WP}/lumo-data"})
    # setup.php derives SKU, stock, descriptions and images from these raw fields
    write(f"{WP}/lumo-data/products.json", json.dumps(PRODUCTS, separators=(",", ":")))

    steps += [
        {"step": "activateTheme", "themeFolderName": "lumo-child"},
        {"step": "activatePlugin", "pluginPath": "lumo-tweaks/lumo-tweaks.php"},
        {"step": "runPHP", "code": (ROOT / "setup.php").read_text(encoding="utf-8")},
    ]
    return {
        "$schema": "https://playground.wordpress.net/blueprint-schema.json",
        "meta": {"title": "Lumo Roastery - WooCommerce demo", "author": "Yevhenii"},
        "landingPage": "/",
        "preferredVersions": {"php": "8.3", "wp": "latest"},
        "features": {"networking": True},
        "login": True,
        "steps": steps,
    }


def main():
    DIST.mkdir(exist_ok=True)
    products = enrich(PRODUCTS)
    write_csv(products, DIST / "products.csv")
    for p in products:  # previews of the generated product images
        (DIST / "images").mkdir(exist_ok=True)
        (DIST / "images" / f"{p['slug']}.svg").write_text(p["svg"], encoding="utf-8")
    bp = build_blueprint(products)
    raw = json.dumps(bp, ensure_ascii=True, separators=(",", ":"))
    (DIST / "blueprint.json").write_text(json.dumps(bp, ensure_ascii=True, indent=2), encoding="utf-8")
    url = "https://playground.wordpress.net/#" + base64.b64encode(raw.encode("ascii")).decode()
    (DIST / "demo-url.txt").write_text(url, encoding="utf-8")
    print(f"{len(products)} products, blueprint {len(raw)/1024:.1f} KB, url {len(url)/1024:.1f} KB")


if __name__ == "__main__":
    main()
