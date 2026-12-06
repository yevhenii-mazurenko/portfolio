#!/usr/bin/env python3
"""Convert a product table/feed (CSV, XLSX or flat XML, e.g. a Base.com export)
into a Shoptet XML feed (SHOP/SHOPITEM, "supplier" schema v10) and validate it
against the official RELAX NG schema.

Usage:
    python to_shoptet.py INPUT [-o shoptet.xml] [--map mapping.json]
                         [--html text|basic] [--max-images 8] [--vat 21]
                         [--currency CZK] [--schema ref/products-supplier-v10.rng]

Reads INPUT, writes the feed and prints a report (warnings per product).
Exit code 1 if the output does not pass the schema.
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
from collections import Counter, OrderedDict
from pathlib import Path

from lxml import etree

HERE = Path(__file__).resolve().parent

# Shoptet field -> candidate source column names (case/diacritics-insensitive).
DEFAULT_MAP = {
    "CODE": ["code", "sku", "kod", "kód", "product_code", "symbol", "id_product", "katalogove_cislo"],
    "EAN": ["ean", "gtin", "barcode"],
    "NAME": ["name", "nazev", "název", "title", "product_name"],
    "SHORT_DESCRIPTION": ["short_description", "kratky_popis", "krátký popis", "description_short"],
    "DESCRIPTION": ["description", "popis", "description_html", "long_description"],
    "MANUFACTURER": ["manufacturer", "vyrobce", "výrobce", "brand", "znacka", "značka"],
    "CATEGORY": ["category", "categories", "kategorie", "category_path", "category_name"],
    "PRICE_VAT": ["price_vat", "price_brutto", "price_gross", "cena_s_dph", "cena", "price"],
    "PRICE": ["price_netto", "price_net", "cena_bez_dph"],
    "STANDARD_PRICE": ["standard_price", "old_price", "puvodni_cena", "původní cena", "rrp"],
    "PURCHASE_PRICE": ["purchase_price", "nakupni_cena", "nákupní cena"],
    "VAT": ["vat", "dph", "tax_rate"],
    "AMOUNT": ["amount", "stock", "quantity", "qty", "sklad", "mnozstvi", "množství"],
    "IMAGES": ["images", "image", "image_url", "obrazky", "obrázky", "photos", "foto"],
    "WEIGHT": ["weight", "hmotnost"],
    "VARIANT_GROUP": ["parent_code", "parent_sku", "parent_id", "group_code", "kod_rodice"],
    "VARIANT_PARAMS": ["variant_params", "parametry_varianty", "variant"],
}

BLOCK_TAGS = r"p|div|br|li|ul|ol|h[1-6]|tr|table|section|article"
BASIC_KEEP = {"p", "br", "ul", "ol", "li", "strong", "b", "em", "i", "h2", "h3", "h4"}


def norm(s: str) -> str:
    s = s.strip().lower()
    trans = str.maketrans("áčďéěíňóřšťúůýž", "acdeeinorstuuyz")
    return re.sub(r"[\s\-]+", "_", s.translate(trans))


# ---------------------------------------------------------------- readers
def read_csv(path: Path) -> list[dict]:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1250", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    dialect = csv.Sniffer().sniff(text[:5000], delimiters=",;\t|")
    return [dict(r) for r in csv.DictReader(text.splitlines(), dialect=dialect)]


def read_xlsx(path: Path) -> list[dict]:
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    header = [str(h).strip() if h is not None else f"col{i}" for i, h in enumerate(next(rows))]
    out = []
    for r in rows:
        if r is None or all(v in (None, "") for v in r):
            continue
        out.append({h: ("" if v is None else str(v)) for h, v in zip(header, r)})
    return out


def read_xml(path: Path) -> list[dict]:
    """Flat XML: root > ITEM* > FIELD. Repeated/nested fields become lists.
    The item tag is the most frequent child tag of the root (or of its only child)."""
    tree = etree.parse(str(path), etree.XMLParser(recover=True, huge_tree=True))
    root = tree.getroot()
    if len(root) == 1 and len(root[0]) > 1:
        root = root[0]
    tags = Counter(etree.QName(c).localname for c in root if isinstance(c.tag, str))
    if not tags:
        return []
    item_tag = tags.most_common(1)[0][0]
    out = []
    for it in root:
        if not isinstance(it.tag, str) or etree.QName(it).localname != item_tag:
            continue
        rec: dict = {}
        for k, v in it.attrib.items():
            rec[k] = v
        for f in it:
            if not isinstance(f.tag, str):
                continue
            name = etree.QName(f).localname
            if len(f):  # nested list, e.g. <images><image>url</image></images>
                vals = ["".join(x.itertext()).strip() for x in f if isinstance(x.tag, str)]
                rec.setdefault(name, [])
                rec[name] = (rec[name] if isinstance(rec[name], list) else [rec[name]]) + vals
            else:
                val = (f.text or "").strip()
                if name in rec:
                    prev = rec[name]
                    rec[name] = (prev if isinstance(prev, list) else [prev]) + [val]
                else:
                    rec[name] = val
        out.append(rec)
    return out


def read_any(path: Path) -> list[dict]:
    ext = path.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        return read_xlsx(path)
    if ext == ".xml":
        return read_xml(path)
    return read_csv(path)


# ---------------------------------------------------------------- cleaning
def clean_html(s: str, mode: str) -> str:
    if not s:
        return ""
    s = html.unescape(s)
    s = re.sub(r"(?is)<(script|style|iframe)[^>]*>.*?</\1>", "", s)
    s = re.sub(r"(?s)<!--.*?-->", "", s)
    if mode == "basic":
        def keep(m):
            tag = m.group(2).lower()
            if tag == "b":
                tag = "strong"
            if tag == "i":
                tag = "em"
            if tag in BASIC_KEEP or tag in ("strong", "em"):
                return f"<{m.group(1)}{tag}>" if tag != "br" else "<br>"
            return " " if re.fullmatch(BLOCK_TAGS, tag) else ""
        s = re.sub(r"<\s*(/?)\s*([a-zA-Z0-9]+)[^>]*>", keep, s)
        s = re.sub(r"<(\w+)>\s*</\1>", "", s)  # empty tags
        s = re.sub(r"[ \t\r\f\v]+", " ", s)
        return re.sub(r"\n\s*\n+", "\n", s).strip()
    # text mode: block tags -> line breaks, everything else dropped
    s = re.sub(rf"(?i)<\s*/?\s*({BLOCK_TAGS})\b[^>]*>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"[ \t\r\f\v ]+", " ", s)
    lines = [ln.strip() for ln in s.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def parse_number(s) -> float | None:
    if s is None:
        return None
    s = str(s).strip()
    if not s:
        return None
    s = re.sub(r"[^\d,.\-]", "", s)
    if s.count(",") and s.count("."):
        # 1.299,00 or 1,299.00 -> decimal separator is the last one
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def fmt_price(x: float) -> str:
    return f"{x:.2f}"


def split_list(v) -> list[str]:
    if v is None:
        return []
    if isinstance(v, list):
        items = v
    else:
        items = re.split(r"[\n|;,]\s*(?=https?://)|\s*\|\s*|\n", str(v))
    return [i.strip() for i in items if i and i.strip()]


def norm_category(c: str) -> str:
    parts = re.split(r"\s*(?:>|/|\||»|\\)\s*", c.strip())
    return " > ".join(p for p in parts if p)[:255]


# ---------------------------------------------------------------- mapping
class Mapper:
    def __init__(self, columns: list[str], user_map: dict | None):
        self.cols = {norm(c): c for c in columns}
        self.map: dict[str, list[str]] = {}
        for field, cands in DEFAULT_MAP.items():
            if user_map and field in user_map:
                v = user_map[field]
                self.map[field] = v if isinstance(v, list) else [v]
                continue
            found = [self.cols[norm(c)] for c in cands if norm(c) in self.cols]
            # numbered image columns: image_1, image2, foto_3 ...
            if field == "IMAGES":
                found += [orig for n, orig in self.cols.items()
                          if re.fullmatch(r"(image|img|foto|photo|obrazek)_?\d+", n) and orig not in found]
            self.map[field] = found[:1] if field not in ("IMAGES", "CATEGORY") else found

    def get(self, rec: dict, field: str):
        for col in self.map.get(field, []):
            v = rec.get(col)
            if v not in (None, "", []):
                return v
        return None

    def get_all(self, rec: dict, field: str) -> list[str]:
        out = []
        for col in self.map.get(field, []):
            v = rec.get(col)
            if field == "CATEGORY" and not isinstance(v, list):
                # several categories: one per line or ';'. '>', '/', '|' are path separators
                out += [c.strip() for c in re.split(r"[\n;]", str(v or "")) if c.strip()]
            else:
                out += split_list(v)
        return out

    def describe(self) -> str:
        return "\n".join(f"  {k:<18} <- {', '.join(v) if v else '(nenalezeno / not found)'}"
                         for k, v in self.map.items())


# ---------------------------------------------------------------- builder
def sub(parent, tag, text=None, **attrs):
    el = etree.SubElement(parent, tag, **attrs)
    if text is not None:
        el.text = str(text)
    return el


def detail(parent, m: Mapper, rec: dict, args, warn):
    code = (m.get(rec, "CODE") or "").strip()
    ean = (m.get(rec, "EAN") or "").strip()
    if code:
        if len(code) > 64:
            warn("CODE > 64 znaků, zkráceno")
            code = code[:64]
        sub(parent, "CODE", code)
    if ean:
        sub(parent, "EAN", ean)
    if not code and not ean:
        warn("chybí CODE i EAN (Shoptet vyžaduje aspoň jedno)")
    vat = parse_number(m.get(rec, "VAT"))
    vat = args.vat if vat is None else (vat * 100 if 0 < vat < 1 else vat)
    sub(parent, "VAT", f"{vat:g}")
    price_vat = parse_number(m.get(rec, "PRICE_VAT"))
    price = parse_number(m.get(rec, "PRICE"))
    if price_vat is None and price is not None:
        price_vat = price * (1 + vat / 100)
    pp = parse_number(m.get(rec, "PURCHASE_PRICE"))
    if pp is not None:
        sub(parent, "PURCHASE_PRICE", fmt_price(pp))
    sp = parse_number(m.get(rec, "STANDARD_PRICE"))
    if sp is not None:
        sub(parent, "STANDARD_PRICE", fmt_price(sp))
    if price_vat is None:
        warn("chybí cena")
    else:
        if price_vat <= 0:
            warn("cena je 0 nebo záporná")
        sub(parent, "PRICE_VAT", fmt_price(price_vat))
    amount = parse_number(m.get(rec, "AMOUNT"))
    if amount is not None:
        st = sub(parent, "STOCK")
        sub(st, "AMOUNT", f"{amount:g}")
    sub(parent, "CURRENCY", args.currency)


def build(records: list[dict], m: Mapper, args):
    shop = etree.Element("SHOP")
    report: OrderedDict[str, list[str]] = OrderedDict()
    stats = Counter()

    # group variants
    groups: OrderedDict[str, list[dict]] = OrderedDict()
    for i, r in enumerate(records):
        g = m.get(r, "VARIANT_GROUP")
        key = f"G:{g}" if g else f"S:{i}"
        groups.setdefault(key, []).append(r)

    seen_codes = Counter((m.get(r, "CODE") or "").strip() for r in records)
    for c, n in seen_codes.items():
        if c and n > 1:
            report.setdefault(f"CODE {c}", []).append(f"duplicitní kód ({n}×)")

    for key, recs in groups.items():
        base = recs[0]
        label = (m.get(base, "VARIANT_GROUP") if key.startswith("G:") else None) \
            or m.get(base, "CODE") or m.get(base, "NAME") or key
        msgs = report.setdefault(str(label), [])
        warn = msgs.append
        item = sub(shop, "SHOPITEM")

        name = re.sub(r"\s+", " ", html.unescape(str(m.get(base, "NAME") or ""))).strip()
        if not name:
            warn("chybí název (NAME)")
        elif len(name) > 250:
            warn("NAME > 250 znaků, zkráceno")
            name = name[:250]
        if name:
            sub(item, "NAME", name)

        sd = clean_html(str(m.get(base, "SHORT_DESCRIPTION") or ""), args.html)
        if sd:
            sub(item, "SHORT_DESCRIPTION", sd)
        raw_desc = str(m.get(base, "DESCRIPTION") or "")
        d = clean_html(raw_desc, args.html)
        if d:
            if d != raw_desc.strip():
                stats["descriptions_cleaned"] += 1
            sub(item, "DESCRIPTION", d)
        else:
            warn("prázdný popis")

        manu = m.get(base, "MANUFACTURER")
        if manu:
            sub(item, "MANUFACTURER", str(manu).strip()[:200])

        cats = []
        for c in m.get_all(base, "CATEGORY"):
            nc = norm_category(c)
            if nc and nc not in cats:
                cats.append(nc)
        if cats:
            ce = sub(item, "CATEGORIES")
            for c in cats:
                sub(ce, "CATEGORY", c)
            sub(ce, "DEFAULT_CATEGORY", cats[0])
        else:
            warn("bez kategorie – produkt nebude v e-shopu vidět v žádné kategorii")

        imgs = []
        for r in recs:  # collect images from all variants
            for u in m.get_all(r, "IMAGES"):
                u = u.strip()
                if not re.match(r"https?://", u):
                    warn(f"neplatná URL obrázku: {u[:60]}")
                    continue
                if u not in imgs:
                    imgs.append(u)
        if len(imgs) > args.max_images:
            warn(f"{len(imgs)} obrázků, ponecháno prvních {args.max_images}")
            imgs = imgs[: args.max_images]
        if imgs:
            ie = sub(item, "IMAGES")
            for u in imgs:
                sub(ie, "IMAGE", u)
        else:
            warn("bez obrázků")

        if key.startswith("G:") and len(recs) > 1:
            ve = sub(item, "VARIANTS")
            for r in recs:
                v = sub(ve, "VARIANT")
                vwarn = lambda s, r=r: warn(f"varianta {m.get(r, 'CODE')}: {s}")
                detail(v, m, r, args, vwarn)
                own = [u for u in m.get_all(r, "IMAGES") if u.strip() in imgs]
                if own:
                    sub(v, "IMAGE_REF", own[0].strip())
                params = sub(v, "PARAMETERS")
                raw = str(m.get(r, "VARIANT_PARAMS") or "")
                pairs = [p.split(":", 1) for p in re.split(r"\s*[|;]\s*", raw) if ":" in p]
                if not pairs:
                    vwarn("chybí parametry varianty (např. 'Barva:červená|Velikost:M')")
                    pairs = [("Varianta", str(m.get(r, "CODE") or "?"))]
                for n_, val in pairs:
                    p = sub(params, "PARAMETER")
                    sub(p, "NAME", n_.strip()[:250])
                    sub(p, "VALUE", val.strip()[:128])
            stats["products_with_variants"] += 1
            stats["variants"] += len(recs)
        else:
            detail(item, m, base, args, warn)
        stats["products"] += 1
        stats["images"] += len(imgs)

    return shop, report, stats


SCHEMA_URL = "https://www.shoptet.cz/export/schema/"
SCHEMA_FILES = ("products-datatype-v10.rng", "products-supplier-v10.rng", "products-complete-v10.rng")


def fetch_schemas(folder: Path) -> None:
    """Download the official Shoptet RELAX NG schemas (not redistributed with this tool)."""
    import urllib.request

    folder.mkdir(parents=True, exist_ok=True)
    for name in SCHEMA_FILES:
        try:
            with urllib.request.urlopen(SCHEMA_URL + name, timeout=30) as r:
                (folder / name).write_bytes(r.read())
        except OSError as e:
            print(f"(Schéma {name} se nepodařilo stáhnout: {e})")
            return
    print(f"Stažena oficiální schémata Shoptet do {folder}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("-o", "--output", default="shoptet.xml")
    ap.add_argument("--map", help="JSON: {\"CODE\": \"sku\", \"IMAGES\": [\"img1\",\"img2\"], ...}")
    ap.add_argument("--html", choices=["text", "basic"], default="basic",
                    help="basic = jen p/br/ul/li/strong/em/h2-h4, bez stylů a skriptů (výchozí); text = úplně bez HTML")
    ap.add_argument("--max-images", type=int, default=8)
    ap.add_argument("--vat", type=float, default=21.0)
    ap.add_argument("--currency", default="CZK")
    ap.add_argument("--schema", default=str(HERE / "ref" / "products-supplier-v10.rng"))
    args = ap.parse_args()

    records = read_any(Path(args.input))
    if not records:
        sys.exit("Vstup neobsahuje žádné produkty / no products in input")
    cols = list(OrderedDict.fromkeys(k for r in records for k in r))
    user_map = json.loads(Path(args.map).read_text(encoding="utf-8")) if args.map else None
    m = Mapper(cols, user_map)

    shop, report, stats = build(records, m, args)
    tree = etree.ElementTree(shop)
    tree.write(args.output, encoding="utf-8", xml_declaration=True, pretty_print=True)

    print(f"Vstup: {args.input} — {len(records)} řádků, {len(cols)} sloupců")
    print("Mapování sloupců:\n" + m.describe())
    print(f"\nVýstup: {args.output}")
    print(f"  produktů: {stats['products']}, s variantami: {stats['products_with_variants']} "
          f"({stats['variants']} variant), obrázků: {stats['images']}, "
          f"vyčištěných popisů: {stats['descriptions_cleaned']}")

    problems = {k: v for k, v in report.items() if v}
    if problems:
        print(f"\nUpozornění ({len(problems)} produktů):")
        for k, v in problems.items():
            print(f"  [{k}] " + "; ".join(v))

    schema_path = Path(args.schema)
    if not schema_path.exists() and schema_path.name.startswith("products-"):
        fetch_schemas(schema_path.parent)
    if schema_path.exists():
        rng = etree.RelaxNG(etree.parse(str(schema_path)))
        ok = rng.validate(etree.parse(args.output))
        print(f"\nValidace proti {schema_path.name}: {'OK' if ok else 'CHYBA'}")
        if not ok:
            for e in list(rng.error_log)[:20]:
                print(f"  řádek {e.line}: {e.message}")
            sys.exit(1)
    else:
        print(f"\n(Schéma {schema_path} nenalezeno, validace přeskočena)")


if __name__ == "__main__":
    main()
