# l10n-qa: automatic checks for a JSON app localization (EN → UK)

A first pass before human proofreading of an app translation. It catches the mechanical errors that break UI or look careless, so the reviewer can spend their time on meaning and tone.

```
python l10n_qa.py demo/en demo/uk --glossary glossary.json --csv demo/report.csv
```

Works with nested i18next / react-intl style JSON. With directories, files are paired by name.

| Check | Example it catches |
|---|---|
| Missing / extra keys | key exists in EN but not in UK |
| Placeholders | `{{total}}` → `{{totl}}`, lost `%s`, `<0>…</0>` tags |
| Plural forms | Ukrainian needs `_one/_few/_many/_other`, EN has only two |
| Untranslated | UK string identical to EN |
| Russian letters, russisms | `ы э ъ ё`, `Повторить` instead of `Повторити` |
| Mixed scripts | `сеcія` with a Latin `c` inside |
| Spacing and punctuation | double spaces, a full stop on a button, lost ellipsis |
| Length | UK more than 1.6× longer than EN, a truncation risk on mobile |
| Glossary | agreed terminology (`glossary.json`) |

The demo has 9 kinds of planted errors and all of them are found. See [`demo/report.txt`](demo/report.txt) and [`demo/report.csv`](demo/report.csv), which opens in Excel.

A second set, [`test/`](test/), checks for false alarms on 50 strings typical of an AI coding-agent app (agents, git, rate limits, devices):

```
python l10n_qa.py test/en test/uk-ok  --glossary glossary.json   # correct translation: 1 hint ("Переглянути diff" is 1.8× longer)
python l10n_qa.py test/en test/uk-bad --glossary glossary.json   # 5 planted errors: all found
```

The "Russian verb form" hint looks only at the first word of a string. Buttons start with the verb (`Повторить`), while `-ить` mid-sentence is usually a normal Ukrainian 3rd-person form (`агент просить дозволу`).

The output is a list of findings for a reviewer, not automatic fixes.
