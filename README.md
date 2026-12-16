# Portfolio: e-commerce, product data, Python automation

Yevhenii Mazurenko. Freelancer based in Slovakia (CET), working in English, Ukrainian and Russian.

Eight small, working demo projects. Each folder has its own README with details and run instructions.

| Project | What it shows | Stack |
|---|---|---|
| [woo-demo](woo-demo/) | **Lumo Roastery**, a WooCommerce demo store: Storefront child theme, custom plugin (grind option saved to orders, free-shipping progress bar, badges, dispatch countdown), EUR / SK+CZ shipping setup, 12-product catalog plus a native WooCommerce CSV import file. Runs in the browser via WordPress Playground, no hosting needed. Includes a **[UX / CRO audit](woo-demo/AUDIT.md)** of the store with 4 fixes implemented. | WordPress, WooCommerce, PHP, Python build script |
| [scraper-demo](scraper-demo/) | Product catalog scraper: walks all pages of a store, collects 1,000 products in parallel with retries, exports a styled Excel file with a per-category summary sheet. | Python, requests, BeautifulSoup, openpyxl |
| [shoptet-feed](shoptet-feed/) | Product export (CSV / XLSX / XML, e.g. Base.com) → **Shoptet XML feed** for Czech/Slovak e-shops: description cleanup, category paths, up to 8 images, variants, CZK prices; validated against Shoptet's official RELAX NG schema, with a report of broken products. | Python, lxml, openpyxl |
| [scrape-kit](scrape-kit/) | Tools for fast scraping jobs: `sniff.py` checks a site before quoting (bot protection, robots.txt, embedded JSON, JS rendering, item cards, pagination); `scrape.py` is one scraper driven by a JSON config per site, with a 5-item sample mode, parallel detail pages fetched once each, number parsing (£, zł, €) and Excel/CSV output. | Python, requests, BeautifulSoup, openpyxl |
| [l10n-qa](l10n-qa/) | Automatic QA of a JSON app localization (EN → UK): placeholders, plural forms, russisms, mixed Latin/Cyrillic, punctuation, length (mobile truncation), glossary; report as CSV. | Python |
| [shorts-maker](shorts-maker/) | Long video to vertical 9:16 Short with word-by-word animated captions: Whisper transcription with word timestamps, ASS captions, ffmpeg render, plus a `.srt` export. | Python, faster-whisper, ffmpeg |
| [photo-reel](photo-reel/) | Photos + a song → vertical 1080×1920 video with cuts on the beat: own beat tracker (FFT onsets, kick-weighted, follows tempo drift), slow zoom/pan, beat pulse, blurred background for landscape photos, title and closing text. | Python, NumPy, Pillow, ffmpeg |
| [audio-clean](audio-clean/) | Speech recording → cleaned audio + transcript: mains hum detection with notches only where needed, noise profile learned from the quietest stretch (ffmpeg afftdn), loudness normalization, Whisper transcript to .txt / .srt / .docx with hallucination filtering. Measured on a demo: noise in pauses down 17 dB, before/after audio and spectrogram included. | Python, NumPy, faster-whisper, ffmpeg |

## Live store demo

The WooCommerce demo boots from a single link stored in [`woo-demo/dist/demo-url.txt`](woo-demo/dist/demo-url.txt). Open the file and paste the link into a browser; the first load takes about 30–60 seconds.

All products, prices and brands in the demos are fictional. The scraper targets [books.toscrape.com](https://books.toscrape.com), a sandbox site made for scraping practice.
