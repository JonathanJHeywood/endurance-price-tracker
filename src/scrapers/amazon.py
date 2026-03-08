import os
import logging
import re
from .base import BaseScraper, PriceResult

logger = logging.getLogger(__name__)
RAINFOREST_KEY = os.environ.get("RAINFOREST_API_KEY")


class AmazonScraper(BaseScraper):
    retailer_id = "amazon"

    def scrape_product(self, product_id, product_config):
        asin = product_config.get("asin")
        if not asin:
            return PriceResult(product_id=product_id, retailer=self.retailer_id,
                               price=None, error="No ASIN configured")

        url = f"https://www.amazon.com/dp/{asin}"

        if RAINFOREST_KEY:
            return self._scrape_via_rainforest(product_id, asin, url)

        logger.warning("[Amazon] No RAINFOREST_API_KEY — falling back to direct scrape")
        return self._scrape_direct(product_id, asin, url)

    def _scrape_via_rainforest(self, product_id, asin, url):
        import requests
        try:
            resp = requests.get("https://api.rainforestapi.com/request", params={
                "api_key": RAINFOREST_KEY,
                "type": "product",
                "asin": asin,
                "amazon_domain": "amazon.com",
            }, timeout=self.timeout)
            data = resp.json()
            product = data.get("product", {})
            price_data = product.get("buybox_winner", {}).get("price", {})
            price = price_data.get("value")
            in_stock = product.get("buybox_winner", {}).get(
                "availability", {}).get("type") == "in_stock"
            return PriceResult(product_id=product_id, retailer=self.retailer_id,
                               price=float(price) if price else None,
                               url=url, in_stock=in_stock, notes="via Rainforest API")
        except Exception as e:
            return PriceResult(product_id=product_id, retailer=self.retailer_id,
                               price=None, url=url, error=str(e))

    def _scrape_direct(self, product_id, asin, url):
        soup = self._get(url)
        if soup is None:
            return PriceResult(product_id=product_id, retailer=self.retailer_id,
                               price=None, url=url, error="Failed to fetch (likely blocked)")
        price = None
        whole = soup.find("span", {"class": "a-price-whole"})
        frac = soup.find("span", {"class": "a-price-fraction"})
        if whole and frac:
            try:
                price = float(f"{whole.get_text().strip().rstrip('.')}.{frac.get_text().strip()}")
            except Exception:
                pass
        if not price:
            el = soup.find("span", {"id": "priceblock_ourprice"})
            if el:
                price = self._parse_price(el.get_text())
        in_stock = soup.find(id="add-to-cart-button") is not None
        return PriceResult(product_id=product_id, retailer=self.retailer_id,
                           price=price, url=url, in_stock=in_stock,
                           notes="direct scrape",
                           error=None if price else "Price not found")
