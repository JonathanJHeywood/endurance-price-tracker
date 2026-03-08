"""
scrapers/rei.py — Scrapes current prices from REI.com product pages.

REI renders prices in a <span> with data-ui="price" or class containing
"Price" — this is relatively stable but may need updating if REI redesigns.
"""

import logging
import re
from .base import BaseScraper, PriceResult

logger = logging.getLogger(__name__)


class REIScraper(BaseScraper):
    retailer_id = "rei"
    base_url = "https://www.rei.com"

    def scrape_product(self, product_id: str, product_config: dict) -> PriceResult:
        url = product_config.get("url")
        if not url:
            return PriceResult(
                product_id=product_id,
                retailer=self.retailer_id,
                price=None,
                url=None,
                error="No URL configured"
            )

        logger.info(f"[REI] Scraping {product_id} from {url}")
        soup = self._get(url)

        if soup is None:
            return PriceResult(
                product_id=product_id,
                retailer=self.retailer_id,
                price=None,
                url=url,
                error="Failed to fetch page"
            )

        price = self._extract_price(soup)
        in_stock = self._check_stock(soup)

        return PriceResult(
            product_id=product_id,
            retailer=self.retailer_id,
            price=price,
            url=url,
            in_stock=in_stock,
            error=None if price else "Price not found in page"
        )

    def _extract_price(self, soup) -> float | None:
        # Strategy 1: data-ui="price" span
        el = soup.find("span", {"data-ui": "price"})
        if el:
            return self._parse_price(el.get_text())

        # Strategy 2: class containing "Price__value"
        el = soup.find("span", class_=re.compile(r"Price.*value", re.I))
        if el:
            return self._parse_price(el.get_text())

        # Strategy 3: JSON-LD structured data
        scripts = soup.find_all("script", {"type": "application/ld+json"})
        for script in scripts:
            try:
                import json
                data = json.loads(script.string or "")
                if isinstance(data, dict) and data.get("@type") == "Product":
                    offers = data.get("offers", {})
                    if isinstance(offers, dict):
                        price = offers.get("price")
                        if price:
                            return float(price)
            except Exception:
                continue

        # Strategy 4: meta[itemprop="price"]
        el = soup.find("meta", {"itemprop": "price"})
        if el and el.get("content"):
            return self._parse_price(el["content"])

        return None

    def _check_stock(self, soup) -> bool:
        # Look for out-of-stock signals
        oos_signals = [
            soup.find(string=re.compile(r"out of stock", re.I)),
            soup.find(string=re.compile(r"sold out", re.I)),
            soup.find("span", {"data-ui": "out-of-stock"}),
        ]
        return not any(oos_signals)
