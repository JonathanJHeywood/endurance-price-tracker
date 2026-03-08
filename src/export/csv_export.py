import csv
import json
import logging
from pathlib import Path
from datetime import datetime
from src.database import get_price_history, get_latest_prices

logger = logging.getLogger(__name__)


def export_csv(output_path, product_name=None, retailer=None, since=None):
    records = get_price_history(product_name_like=product_name,
                                retailer=retailer, since=since)
    if not records:
        logger.warning("No records to export")
        return 0
    fieldnames = ["name", "category", "unit", "retailer", "price", "currency",
                  "in_stock", "source", "scraped_at", "url", "notes"]
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)
    logger.info(f"Exported {len(records)} records to {output_path}")
    return len(records)


def export_json(output_path, product_name=None, retailer=None, since=None):
    records = get_price_history(product_name_like=product_name,
                                retailer=retailer, since=since)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, default=str)
    logger.info(f"Exported {len(records)} records to {output_path}")
    return len(records)


def export_summary_table(output_path):
    rows = get_latest_prices()
    if not rows:
        logger.warning("No current price data. Run scrape first.")
        return 0
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["name", "category", "unit", "retailer",
                                                "price", "currency", "in_stock",
                                                "scraped_at", "url"])
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def print_price_table(product_name=None):
    records = get_price_history(product_name_like=product_name)
    if not records:
        print("No records found.")
        return
    from collections import defaultdict
    grouped = defaultdict(list)
    for r in records:
        grouped[r["name"]].append(r)
    for name, rows in grouped.items():
        print(f"\n{'─'*70}")
        print(f"  {name}")
        unit = rows[0].get("unit", "")
        if unit:
            print(f"  Unit: {unit}")
        print(f"{'─'*70}")
        print(f"  {'Date':<12} {'Retailer':<22} {'Price':>8}  {'Source'}")
        print(f"  {'─'*11} {'─'*21} {'─'*8}  {'─'*10}")
        for r in rows:
            date = r["scraped_at"][:10]
            price = f"${r['price']:.2f}" if r["price"] else "  n/a"
            print(f"  {date:<12} {r['retailer']:<22} {price:>8}  {r['source']}")
    print()
