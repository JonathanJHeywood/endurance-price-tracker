import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database import init_db, upsert_product, insert_price, price_summary
from src.scrapers.rei import REIScraper
from src.scrapers.running_warehouse import RunningWarehouseScraper
from src.scrapers.amazon import AmazonScraper
from src.history.wayback import scrape_wayback_history
from src.export.csv_export import export_csv, export_json, export_summary_table, print_price_table

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s  %(levelname)-8s  %(message)s",
                    datefmt="%H:%M:%S")
logger = logging.getLogger(__name__)

CONFIG_PATH = Path(__file__).parent.parent / "config" / "products.yaml"
SCRAPERS = {"rei": REIScraper, "running_warehouse": RunningWarehouseScraper,
            "amazon": AmazonScraper}


def load_config():
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f)


def sync_products_to_db(config):
    for p in config.get("products", []):
        upsert_product(product_id=p["id"], name=p["name"],
                       category=p.get("category"), unit=p.get("unit"),
                       notes=p.get("notes"))


def cmd_scrape(args):
    config = load_config()
    init_db()
    sync_products_to_db(config)
    settings = config.get("settings", {})
    run_at = datetime.utcnow().isoformat()
    products = config.get("products", [])
    if args.product:
        products = [p for p in products if args.product.lower() in p["name"].lower()]
        if not products:
            print(f"No products matched '{args.product}'")
            return
    scrapers_cache = {}
    for product in products:
        print(f"\n📦  {product['name']}")
        for retailer_id, retailer_config in product.get("retailers", {}).items():
            if retailer_id not in SCRAPERS:
                continue
            if args.retailer and retailer_id != args.retailer:
                continue
            if retailer_id not in scrapers_cache:
                scrapers_cache[retailer_id] = SCRAPERS[retailer_id](
                    delay_min=settings.get("request_delay_min", 2),
                    delay_max=settings.get("request_delay_max", 5),
                    timeout=settings.get("timeout", 15),
                    retries=settings.get("retries", 3),
                )
            result = scrapers_cache[retailer_id].scrape_product(product["id"], retailer_config)
            if result.price:
                insert_price(product_id=product["id"], retailer=retailer_id,
                             price=result.price, url=result.url,
                             in_stock=result.in_stock, source="scrape",
                             scraped_at=run_at)
                status = "✅"
            else:
                status = "⚠️ "
            stock_str = "in stock" if result.in_stock else "OUT OF STOCK"
            price_str = f"${result.price:.2f}" if result.price else "n/a"
            err_str = f"  [{result.error}]" if result.error else ""
            print(f"  {status}  {retailer_id:<22} {price_str:>8}  {stock_str}{err_str}")
    print(f"\n✓ Scrape complete — {run_at[:19]}")


def cmd_history(args):
    print_price_table(product_name=args.product)


def cmd_wayback(args):
    config = load_config()
    init_db()
    sync_products_to_db(config)
    products = [p for p in config["products"]
                if args.product.lower() in p["name"].lower()]
    if not products:
        print(f"No products matched '{args.product}'")
        return
    for product in products:
        print(f"\n🕰️  Wayback Machine history for: {product['name']}")
        for retailer_id, retailer_config in product.get("retailers", {}).items():
            url = retailer_config.get("url")
            if not url:
                continue
            if args.retailer and retailer_id != args.retailer:
                continue
            print(f"\n  Retailer: {retailer_id}  |  {url[:60]}...")
            results = scrape_wayback_history(
                product_id=product["id"], retailer=retailer_id, url=url,
                years_back=args.years, max_snapshots=args.max_snapshots,
                save_to_db=not args.no_save)
            if results:
                print(f"  {'Date':<12} {'Price':>8}")
                print(f"  {'─'*11} {'─'*8}")
                for r in results:
                    print(f"  {r['date']:<12} ${r['price']:>7.2f}")
            else:
                print("  No archived prices found.")


def cmd_export(args):
    fmt = args.format.lower()
    output = args.output or f"data/prices_export_{datetime.utcnow().strftime('%Y%m%d')}.{fmt}"
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    if args.summary:
        count = export_summary_table(output)
    elif fmt == "json":
        count = export_json(output, product_name=args.product, retailer=args.retailer)
    else:
        count = export_csv(output, product_name=args.product, retailer=args.retailer)
    print(f"✓ Exported {count} records to {output}")


def cmd_summary(args):
    config = load_config()
    products = config.get("products", [])
    if args.product:
        products = [p for p in products if args.product.lower() in p["name"].lower()]
    print(f"\n{'Product':<45} {'Count':>6} {'Min':>8} {'Avg':>8} {'Max':>8}  {'Since':<12}")
    print("─" * 95)
    for p in products:
        stats = price_summary(p["id"])
        if not stats or stats["count"] == 0:
            continue
        print(f"{p['name']:<45} {stats['count']:>6} "
              f"${stats['min_price']:>7.2f} ${stats['avg_price']:>7.2f} "
              f"${stats['max_price']:>7.2f}  {str(stats['earliest'])[:10]:<12}")


def cmd_add_product(args):
    config = load_config()
    new_product = {
        "id": args.name.lower().replace(" ", "_"),
        "name": args.name,
        "category": args.category or "Other",
        "unit": args.unit or "",
        "retailers": {}
    }
    if args.rei_url:
        new_product["retailers"]["rei"] = {"url": args.rei_url}
    if args.amazon_asin:
        new_product["retailers"]["amazon"] = {"asin": args.amazon_asin}
    if args.rw_url:
        new_product["retailers"]["running_warehouse"] = {"url": args.rw_url}
    config["products"].append(new_product)
    with open(CONFIG_PATH, "w") as f:
        yaml.dump(config, f, allow_unicode=True, default_flow_style=False)
    print(f"✓ Added product: {args.name}")


def main():
    parser = argparse.ArgumentParser(description="🏔️  Endurance Price Tracker")
    sub = parser.add_subparsers(dest="command", required=True)

    p_scrape = sub.add_parser("scrape", help="Scrape current prices")
    p_scrape.add_argument("--product", help="Filter by product name")
    p_scrape.add_argument("--retailer", help="Only scrape this retailer")
    p_scrape.set_defaults(func=cmd_scrape)

    p_hist = sub.add_parser("history", help="Show price history")
    p_hist.add_argument("product", help="Product name")
    p_hist.set_defaults(func=cmd_history)

    p_wb = sub.add_parser("wayback", help="Fetch history from Wayback Machine")
    p_wb.add_argument("product", help="Product name")
    p_wb.add_argument("--years", type=int, default=5)
    p_wb.add_argument("--retailer", help="Only check this retailer")
    p_wb.add_argument("--max-snapshots", type=int, default=20, dest="max_snapshots")
    p_wb.add_argument("--no-save", action="store_true", dest="no_save")
    p_wb.set_defaults(func=cmd_wayback)

    p_exp = sub.add_parser("export", help="Export to CSV or JSON")
    p_exp.add_argument("--format", default="csv", choices=["csv", "json"])
    p_exp.add_argument("--output", help="Output file path")
    p_exp.add_argument("--product", help="Filter by product")
    p_exp.add_argument("--retailer", help="Filter by retailer")
    p_exp.add_argument("--summary", action="store_true")
    p_exp.set_defaults(func=cmd_export)

    p_sum = sub.add_parser("summary", help="Price statistics")
    p_sum.add_argument("product", nargs="?")
    p_sum.set_defaults(func=cmd_summary)

    p_add = sub.add_parser("add-product", help="Add a new product")
    p_add.add_argument("--name", required=True)
    p_add.add_argument("--category", default="Other")
    p_add.add_argument("--unit")
    p_add.add_argument("--rei-url", dest="rei_url")
    p_add.add_argument("--amazon-asin", dest="amazon_asin")
    p_add.add_argument("--rw-url", dest="rw_url")
    p_add.set_defaults(func=cmd_add_product)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
