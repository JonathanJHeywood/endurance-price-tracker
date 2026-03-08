"""
scrapers/amazon.py — Amazon price scraper.

Amazon aggressively blocks scrapers. This module provides two strategies:
  1. Rainforest API (recommended — set RAINFOREST_API_KEY env var)
  2. Direct HTML scraping (less reliable, may require playwright/selenium)

Rainforest API is free-tier friendly for personal use: https://www.rainforestapi.com/
"""

import os
import logging
import json
import re
import time
from .base import BaseScraper, PriceResult

logger = logging.getLogger(__name__)

RAINFOREST_KEY = os.environ.get("RAINFOREST_API_KEY")


class AmazonScraper(BaseScraper):
    retailer_id = "amazon"
    RAINFOREST_ENDPOINT = "https://api.rainforestapi.com/request"

    def scrape_product(self, product_id: str, product_config: dict) -> PriceResult:
        asin = product_config.get("asin")
        search_term = product_config.get("search_term")

        if not asin and not search_term:
            return PriceResult(
                product_id=product_id, retailer=self.retailer_id,
                price=None, error="No ASIN or search_term configured"
            )

        url = f"https://www.amazon.com/dp/{asin}" if asin else None

        # Strategy 1: Rainforest API (most reliable)
        if RAINFOREST_KEY and asin:
            return self._scrape_via_rainforest(product_id, asin, url)

        # Strategy 2: Direct HTML scrape (unreliable without rotating proxies)
        if asin:
            logger.warning("[Amazon] No RAINFOREST_API_KEY set; falling back to direct scrape (may fail)")
            return self._scrape_direct(product_id, asin, url)

        return PriceResult(
            product_id=product_id, retailer=self.retailer_id,
            price=None, url=url,
            error="Set RAINFOREST_API_KEY for reliable Amazon pricing"
        )

    def _scrape_via_rainforest(self, product_id: str, asin: str, url: str) -> PriceResult:
        import requests
        try:
            resp = requests.get(self.RAINFOREST_ENDPOINT, params={
                "api_key": RAINFOREST_KEY,
                "type": "product",
                "asin": asin,
                "amazon_domain": "amazon.com",
            }, timeout=self.timeout)
            data = resp.json()

            product = data.get("product", {})
            price_data = product.get("buybox_winner", {}).get("price", {})
            price = price_data.get("value")
            in_stock = product.get("buybox_winner", {}).get("availability", {}).get("type") == "in_stock"

            return PriceResult(
                product_id=product_id,
                retailer=self.retailer_id,
                price=float(price) if price else None,
                url=url,
                in_stock=in_stock,
                notes="via Rainforest API"
            )
        except Exception as e:
            logger.error(f"[Amazon/Rainforest] Error: {e}")
            return PriceResult(
                product_id=product_id, retailer=self.retailer_id,
                price=None, url=url, error=str(e)
            )

    def _scrape_direct(self, product_id: str, asin: str, url: str) -> PriceResult:
        """
        Direct HTML scraping of Amazon product pages.
        Amazon frequently changes markup and blocks bots — use Rainforest API for reliability.
        """
        soup = self._get(url)
        if soup is None:
            return PriceResult(
                product_id=product_id, retailer=self.retailer_id,
                price=None, url=url, error="Failed to fetch (likely blocked)"
            )

        price = None

        # Try multiple known Amazon price selectors
        selectors = [
            ("span", {"class": "a-price-whole"}),
            ("span", {"id": "priceblock_ourprice"}),
            ("span", {"id": "priceblock_dealprice"}),
            ("span", {"class": re.compile(r"a-color-price")}),
        ]
        for tag, attrs in selectors:
            el = soup.find(tag, attrs)
            if el:
                price = self._parse_price(el.get_text())
                if price:
                    break

        # Handle .whole + .fraction
        if price is None:
            whole = soup.find("span", {"class": "a-price-whole"})
            frac = soup.find("span", {"class": "a-price-fraction"})
            if whole and frac:
                try:
                    price = float(f"{whole.get_text().strip().rstrip('.')}.{frac.get_text().strip()}")
                except Exception:
                    pass

        in_stock = soup.find(id="add-to-cart-button") is not None

        return PriceResult(
            product_id=product_id,
            retailer=self.retailer_id,
            price=price,
            url=url,
            in_stock=in_stock,
            notes="direct scrape (unreliable)",
            error=None if price else "Price not found (Amazon may have blocked request)"
        )
