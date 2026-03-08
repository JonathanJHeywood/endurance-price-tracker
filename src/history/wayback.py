import time
import logging
import random
import json
import re
from datetime import datetime, timedelta
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

CDX_API = "http://web.archive.org/cdx/search/cdx"
WAYBACK_BASE = "https://web.archive.org/web"


def get_snapshots(url, from_date=None, to_date=None, max_results=20):
    params = {
        "url": url,
        "output": "json",
        "fl": "timestamp,statuscode,original",
        "filter": "statuscode:200",
        "limit": max_results,
    }
    if from_date:
        params["from"] = from_date
    if to_date:
        params["to"] = to_date
    try:
        resp = requests.get(CDX_API, params=params, timeout=15)
        resp.raise_for_status()
        rows = resp.json()
        if not rows or len(rows) < 2:
            return []
        headers = rows[0]
        return [dict(zip(headers, row)) for row in rows[1:]]
    except Exception as e:
        logger.error(f"[Wayback CDX] Error: {e}")
        return []


def fetch_archived_page(timestamp, original_url):
    archived_url = f"{WAYBACK_BASE}/{timestamp}/{original_url}"
    try:
        time.sleep(random.uniform(2, 4))
        resp = requests.get(archived_url, timeout=20, headers={
            "User-Agent": "Mozilla/5.0 (personal price history research tool)"
        })
        resp.raise_for_status()
        return BeautifulSoup(resp.text, "html.parser")
    except Exception as e:
        logger.warning(f"[Wayback] Failed to fetch {archived_url}: {e}")
        return None


def extract_price_from_archived(soup):
    for script in soup.find_all("script", {"type": "application/ld+json"}):
        try:
            data = json.loads(script.string or "")
            if isinstance(data, dict) and data.get("@type") == "Product":
                offers = data.get("offers", {})
                if isinstance(offers, dict):
                    price = offers.get("price") or offers.get("lowPrice")
                    if price:
                        return float(str(price).replace(",", ""))
        except Exception:
            continue

    el = soup.find("meta", {"itemprop": "price"})
    if el and el.get("content"):
        try:
            return float(el["content"].replace(",", ""))
        except Exception:
            pass

    el = soup.find("meta", {"property": "product:price:amount"})
    if el and el.get("content"):
        try:
            return float(el["content"].replace(",", ""))
        except Exception:
            pass

    text = soup.get_text()
    prices_found = re.findall(r'\$\s?(\d{1,3}(?:\.\d{2})?)', text)
    if prices_found:
        from collections import Counter
        valid = [float(p) for p in prices_found if 1.0 <= float(p) <= 500.0]
        if valid:
            return Counter(valid).most_common(1)[0][0]

    return None


def scrape_wayback_history(product_id, retailer, url, years_back=6,
                           max_snapshots=20, save_to_db=True):
    from src.database import insert_price
    to_date = datetime.utcnow().strftime("%Y%m%d")
    from_date = (datetime.utcnow() - timedelta(days=365 * years_back)).strftime("%Y%m%d")

    logger.info(f"[Wayback] Looking up history for {product_id} / {retailer}")
    snapshots = get_snapshots(url, from_date=from_date, to_date=to_date,
                              max_results=max_snapshots)
    if not snapshots:
        logger.warning(f"[Wayback] No snapshots found for {url}")
        return []

    step = max(1, len(snapshots) // min(max_snapshots, len(snapshots)))
    sampled = snapshots[::step][:max_snapshots]
    logger.info(f"[Wayback] Found {len(snapshots)} snapshots, sampling {len(sampled)}")

    results = []
    for snap in sampled:
        ts = snap["timestamp"]
        date_str = f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"
        soup = fetch_archived_page(ts, url)
        if soup is None:
            continue
        price = extract_price_from_archived(soup)
        archived_url = f"{WAYBACK_BASE}/{ts}/{url}"
        if price:
            logger.info(f"[Wayback] {date_str}: ${price:.2f}")
            results.append({"date": date_str, "price": price, "url": archived_url})
            if save_to_db:
                insert_price(product_id=product_id, retailer=retailer,
                             price=price, url=archived_url, source="wayback",
                             scraped_at=f"{date_str}T12:00:00")
    return results
