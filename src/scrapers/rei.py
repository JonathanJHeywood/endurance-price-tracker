import logging
import re
import json
from .base import BaseScraper, PriceResult

logger = logging.getLogger(__name__)


class REIScraper(BaseScraper):
    retailer_id = "rei"

    def scrape_product(self, product_id, product_config):
        url = product_config.get("url")
        if not url:
            return PriceResult(product_id=product_id, retailer=self.retailer_id,
                               price=None, error="No URL configured")

        logger.info(f"[REI] Scraping {product_id}")
        soup = self._get(url)
        if soup is None:
            return PriceResult(product_id=product_id, retailer=self.retailer_id,
                               price=None, url=url, error="Failed to fetch page")

        price = self._extract_price(soup)
        in_stock = self._check_stock(soup)
        return PriceResult(product_id=product_id, retailer=self.retailer_id,
                           price=price, url=url, in_stock=in_stock,
                           error=None if price else "Price not found")

    def _extract_price(self, soup):
        el = soup.find("span", {"data-ui": "price"})
        if el:
            return self._parse_price(el.get_text())

        el = soup.find("span", class_=re.compile(r"Price.*value", re.I))
        if el:
            return self._parse_price(el.get_text())

        for script in soup.find_all("script", {"type": "application/ld+json"}):
            try:
                data = json.loads(script.string or "")
                if isinstance(data, dict) and data.get("@type") == "Product":
                    offers = data.get("offers", {})
                    if isinstance(offers, dict):
                        price = offers.get("price")
                        if price:
                            return float(price)
            except Exception:
                continue

        el = soup.find("meta", {"itemprop": "price"})
        if el and el.get("content"):
            return self._parse_price(el["content"])

        return None

    def _check_stock(self, soup):
        oos = soup.find(string=re.compile(r"out of stock|sold out", re.I))
        return oos is None
