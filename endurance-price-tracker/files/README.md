# 🏔️ Endurance Price Tracker

A Python toolkit for tracking **current and historical prices** of endurance sports nutrition and gear products across major retailers. Built for athletes, coaches, and content creators in the trail running, cycling, and backcountry skiing communities.

---

## Features

- **Live price scraping** from REI, Running Warehouse, Amazon, and Clever Training
- **Wayback Machine lookups** for archived historical pricing
- **Google Shopping history** via SerpAPI (optional)
- **Local SQLite database** — prices accumulate over time with each run
- **CLI interface** — query, update, compare, and export from the terminal
- **CSV / JSON export** — ready for blog posts, summary tables, or further analysis
- **Configurable product catalog** — works for any product, not just nutrition

---

## Supported Products (Default Catalog)

| Product | Category |
|---|---|
| Clif Bloks Energy Chews (18-pack) | Nutrition |
| SIS Beta Fuel Gel | Nutrition |
| Precision Hydration 1500 | Nutrition |
| Skratch Labs High Carb Mix | Nutrition |
| Tailwind Endurance Fuel | Nutrition |
| GU Energy Gel (24-pack) | Nutrition |
| Maurten Gel 100 | Nutrition |
| Spring Energy Canaberry | Nutrition |

All products are fully configurable via `config/products.yaml`.

---

## Installation

```bash
git clone https://github.com/yourusername/endurance-price-tracker.git
cd endurance-price-tracker
pip install -r requirements.txt
playwright install chromium
```

### Optional: SerpAPI key for Google Shopping history
```bash
export SERPAPI_KEY="your_key_here"
```

---

## Quick Start

```bash
# Scrape current prices for all products
python -m src.cli scrape

# Show price history for a specific product
python -m src.cli history "Clif Bloks"

# Look up archived prices from Wayback Machine
python -m src.cli wayback "Clif Bloks" --years 5

# Export everything to CSV
python -m src.cli export --format csv --output data/prices_export.csv

# Add a custom product
python -m src.cli add-product --name "Huma Gel" --category "Nutrition" \
  --rei-url "https://www.rei.com/product/..." \
  --amazon-asin "B07XXXXX"
```

---

## Scheduling (Automated Weekly Scrapes)

Add to crontab for weekly price tracking:

```bash
# Run every Sunday at 8am
0 8 * * 0 cd /path/to/endurance-price-tracker && python -m src.cli scrape >> logs/cron.log 2>&1
```

---

## Output Example

```
Product: Clif Bloks Energy Chews (18-pack)
─────────────────────────────────────────
Date        REI      RunWarehouse  Amazon   Notes
2019-01-15  $22.95   $21.99        $23.50   
2021-06-10  $48.99   $49.95        $51.20   Supply chain spike
2023-03-01  $50.95   $49.99        $52.00   
2025-07-15  $29.95   $28.99        $31.50   Significant drop
2026-03-08  $29.95   $28.99        $30.10   Current
```

---

## Project Structure

```
endurance-price-tracker/
├── src/
│   ├── cli.py              # Command-line interface
│   ├── database.py         # SQLite schema and queries
│   ├── scrapers/
│   │   ├── rei.py          # REI scraper
│   │   ├── running_warehouse.py
│   │   ├── amazon.py       # Amazon (via Rainforest API or scraping)
│   │   └── base.py         # Base scraper class
│   ├── history/
│   │   ├── wayback.py      # Wayback Machine CDX API
│   │   └── google_shopping.py  # SerpAPI Google Shopping
│   └── export/
│       ├── csv_export.py
│       └── json_export.py
├── config/
│   └── products.yaml       # Product catalog
├── data/
│   └── prices.db           # SQLite database (gitignored)
├── tests/
│   └── test_scrapers.py
├── requirements.txt
└── README.md
```

---

## Ethics & Rate Limiting

This tool is designed for **personal and research use**. The scrapers:
- Respect `robots.txt` where possible
- Include configurable delays between requests (default: 2–5 seconds)
- Use realistic User-Agent strings
- Cache responses to minimize redundant requests

Do not use this tool for commercial data harvesting or at high frequency against any single retailer.

---

## Contributing

PRs welcome! To add a new retailer scraper, subclass `BaseScraper` in `src/scrapers/base.py` and register it in `config/products.yaml`.

---

## License

MIT
