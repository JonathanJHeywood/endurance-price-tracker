import random
import time
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


@dataclass
class PriceResult:
    product_id: str
    retailer: str
    price: Optional[float]
    currency: str = "USD"
    url: Optional[str] = None
    in_stock: bool = True
    notes: Optional[str] = None
    error: Optional[str] = None


class BaseScraper(ABC):
    retailer_id: str = "base"

    DEFAULT_HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }

    def __init__(self, delay_min=2.0, delay_max=5.0, timeout=15, retries=3):
        self.delay_min = delay_min
        self.delay_max = delay_max
        self.timeout = timeout
        self.retries = retries
        self.session = requests.Session()
        self.session.headers.update(self.DEFAULT_HEADERS)

    def _wait(self):
        time.sleep(random.uniform(self.delay_min, self.delay_max))

    def _get(self, url):
        for attempt in range(1, self.retries + 1):
            try:
                self._wait()
                resp = self.session.get(url, timeout=self.timeout)
                resp.raise_for_status()
                return BeautifulSoup(resp.text, "html.parser")
            except requests.RequestException as e:
                logger.warning(f"Attempt {attempt}/{self.retries} failed for {url}: {e}")
                if attempt == self.retries:
                    return None
        return None

    @staticmethod
    def _parse_price(text):
        if not text:
            return None
        match = re.search(r"\$?\s*([\d,]+\.?\d*)", text.replace(",", ""))
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                return None
        return None

    @abstractmethod
    def scrape_product(self, product_id, product_config):
        ...
