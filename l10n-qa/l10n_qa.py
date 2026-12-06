#!/usr/bin/env python3
"""Automatic QA of a JSON localization (EN source vs UK translation).

Usage:
    python l10n_qa.py EN_DIR_OR_FILE UK_DIR_OR_FILE [--csv report.csv] [--glossary glossary.json]

Works with nested JSON (i18next / react-intl style). For directories, files are
paired by name. Checks per key:
  missing / extra keys, empty or untranslated values (identical to EN),
  placeholder mismatch ({{x}}, {x}, %s, %1$s, $t(...), <0>…</0> tags),
  i18next plural suffixes (Ukrainian needs _one/_few/_many/_other),
  Russian-only letters (ы э ъ ё), mixed Latin/Cyrillic inside one word,
  leading/trailing/double spaces, final punctuation and ellipsis mismatch,
  length ratio > 1.6 (risk of truncation in mobile UI),
  glossary terms (EN term present -> expected UK term).
The output is a list of findings for a human reviewer, not automatic fixes.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

PH = re.compile(r"\{\{\s*[\w.\-]+\s*(?:,[^}]*)?\}\}|\{[\w.\-]+(?:,[^{}]*(?:\{[^{}]*\}[^{}]*)*)?\}|%(?:\d+\$)?[sdif@]|\$t\([^)]*\)|</?\d+>|</?[a-z]+\s*/?>")
RU_ONLY = re.compile(r"[ыэъёЫЭЪЁ]")
MIXED = re.compile(r"\b(?=\w*[a-zA-Z])(?=\w*[а-яА-ЯіїєґІЇЄҐ])\w+\b")
PLURAL_SUFFIX = re.compile(r"_(zero|one|two|few|many|other)$")
UK_PLURALS = {"one", "few", "many", "other"}
# soft hints: Russian infinitive endings (UK uses -ти) and frequent UI russisms
RU_ENDING = re.compile(r"(?<!\w)[а-яіїєґ]{3,}(?:ить|ать|еть|ять)(?:ся)?(?!\w)", re.I)
RUSSISMS = {"настройки", "отмена", "удалить", "сохранить", "ошибка", "поиск", "пользователь",
            "приложение", "сообщение", "включить", "выключить", "загрузка", "получить",
            "являється", "слідуючий", "приймати участь", "на протязі", "співпадає", "міроприємство"}


def flatten(d, prefix=""):
    out = {}
    if isinstance(d, dict):
        for k, v in d.items():
            out.update(flatten(v, f"{prefix}.{k}" if prefix else str(k)))
    elif isinstance(d, list):
        for i, v in enumerate(d):
            out.update(flatten(v, f"{prefix}[{i}]"))
    else:
        out[prefix] = "" if d is None else str(d)
    return out


def load_pairs(en: Path, uk: Path):
    if en.is_file():
        yield en.name, en, uk
        return
    for f in sorted(en.rglob("*.json")):
        rel = f.relative_to(en)
        yield str(rel), f, uk / rel


def placeholders(s):
    return sorted(re.sub(r"\s+", "", m) for m in PH.findall(s))


def check(file, en_map, uk_map, glossary, findings):
    def add(key, kind, detail, en="", uk=""):
        findings.append({"file": file, "key": key, "type": kind, "detail": detail,
                         "en": en, "uk": uk})

    for key in en_map:
        base = PLURAL_SUFFIX.sub("", key)
        if key not in uk_map and not PLURAL_SUFFIX.search(key):
            add(key, "missing", "ключ є в EN, немає в UK", en_map[key])
    for key in uk_map:
        if key not in en_map and not PLURAL_SUFFIX.search(key):
            add(key, "extra", "ключ є в UK, немає в EN", "", uk_map[key])

    # plurals: group by base key
    bases = {PLURAL_SUFFIX.sub("", k) for k in en_map if PLURAL_SUFFIX.search(k)}
    for b in sorted(bases):
        have = {m.group(1) for k in uk_map if k.startswith(b + "_") and (m := PLURAL_SUFFIX.search(k))
                and PLURAL_SUFFIX.sub("", k) == b}
        lack = UK_PLURALS - have
        if lack:
            add(b, "plural", f"для української потрібні форми {sorted(UK_PLURALS)}, бракує {sorted(lack)}")

    for key, en in en_map.items():
        if key not in uk_map:
            # plural key: compare with the UK _other form if present
            continue
        uk = uk_map[key]
        if not uk.strip():
            add(key, "empty", "порожній переклад", en, uk); continue
        if uk.strip() == en.strip() and re.search(r"[a-zA-Z]{3,}", en) and len(en) > 3:
            add(key, "untranslated", "збігається з англійським (перевірити: бренд/термін чи пропуск)", en, uk)
        pe, pu = placeholders(en), placeholders(uk)
        if pe != pu:
            add(key, "placeholder", f"EN {pe} ≠ UK {pu}", en, uk)
        if RU_ONLY.search(uk):
            add(key, "russian_letter", f"російські літери: {''.join(sorted(set(RU_ONLY.findall(uk))))}", en, uk)
        # only the first word: buttons/actions start with the verb ("Повторить"), while
        # mid-sentence -ить is usually a normal UK 3rd-person form ("агент просить дозволу")
        # "{{agent}} просить ...": the first word is a variable, so nothing is flagged
        first = uk.strip().split(" ", 1)[0].strip(".,!?:;…«»\"'")
        if RU_ENDING.fullmatch(first):
            add(key, "maybe_russism", f"«{first}» — схоже на російську форму (укр. інфінітив на -ти); перевірити", en, uk)
        low = uk.lower()
        for r in RUSSISMS:
            if r in low:
                add(key, "russism", f"«{r}» — русизм/калька", en, uk)
        for w in MIXED.findall(uk):
            add(key, "mixed_script", f"латиниця й кирилиця в одному слові: «{w}»", en, uk)
        if uk != uk.strip() and en == en.strip():
            add(key, "spaces", "зайві пробіли на початку/в кінці", en, uk)
        if "  " in uk and "  " not in en:
            add(key, "spaces", "подвійний пробіл", en, uk)
        if en.rstrip().endswith("...") or en.rstrip().endswith("…"):
            if not (uk.rstrip().endswith("…") or uk.rstrip().endswith("...")):
                add(key, "punctuation", "в EN три крапки, в UK немає", en, uk)
        e_end, u_end = en.rstrip()[-1:], uk.rstrip()[-1:]
        if e_end in ".!?:" and not en.rstrip().endswith("...") and u_end not in ".!?:…" and e_end != u_end:
            add(key, "punctuation", f"EN закінчується «{e_end}», UK — ні", en, uk)
        if e_end not in ".!?:…" and u_end == "." and not en.rstrip().endswith("."):
            add(key, "punctuation", "в UK зайва крапка в кінці (кнопки/заголовки без крапки)", en, uk)
        if len(en) >= 8 and len(uk) / max(len(en), 1) > 1.6:
            add(key, "length", f"UK довший у {len(uk)/len(en):.1f}× — ризик обрізання на телефоні", en, uk)
        en_text = PH.sub(" ", en)  # {{agent}} is a variable, not the word "agent"
        for term, expected in glossary.items():
            if re.search(rf"\b{re.escape(term)}\b", en_text, re.I):
                exp = expected if isinstance(expected, list) else [expected]
                if not any(e.lower() in uk.lower() for e in exp):
                    add(key, "glossary", f"«{term}» → очікується {' / '.join(exp)}", en, uk)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("en"); ap.add_argument("uk")
    ap.add_argument("--csv", help="зберегти звіт у CSV (UTF-8 з BOM, відкривається в Excel)")
    ap.add_argument("--glossary", help="JSON {\"session\": \"сесія\", \"token\": [\"токен\", \"токени\"]}")
    args = ap.parse_args()
    glossary = json.loads(Path(args.glossary).read_text(encoding="utf-8")) if args.glossary else {}

    findings, n_keys = [], 0
    for name, ef, uf in load_pairs(Path(args.en), Path(args.uk)):
        en_map = flatten(json.loads(ef.read_text(encoding="utf-8")))
        if not uf.exists():
            findings.append({"file": name, "key": "*", "type": "missing_file", "detail": "немає UK-файлу",
                             "en": "", "uk": ""}); continue
        uk_map = flatten(json.loads(uf.read_text(encoding="utf-8")))
        n_keys += len(en_map)
        check(name, en_map, uk_map, glossary, findings)

    by_type = {}
    for f in findings:
        by_type[f["type"]] = by_type.get(f["type"], 0) + 1
    print(f"Ключів EN: {n_keys}, знахідок: {len(findings)}")
    for t, n in sorted(by_type.items(), key=lambda x: -x[1]):
        print(f"  {t:<15} {n}")
    print()
    for f in findings:
        print(f"[{f['type']}] {f['file']} :: {f['key']} — {f['detail']}")
        if f["en"] or f["uk"]:
            print(f"    EN: {f['en'][:120]}\n    UK: {f['uk'][:120]}")
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=["file", "key", "type", "detail", "en", "uk"])
            w.writeheader(); w.writerows(findings)
        print(f"\nCSV: {args.csv}")


if __name__ == "__main__":
    sys.exit(main())
