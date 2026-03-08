"""
database.py — SQLite schema, initialization, and query helpers
for the Endurance Price Tracker.
"""

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

DB_PATH = Path(__file__).parent.parent / "data" / "prices.db"


def _resolve(db_path):
    """Always resolve to current module-level DB_PATH if None passed."""
    return db_path if db_path is not None else DB_PATH


def get_connection(db_path=None) -> sqlite3.Connection:
    p = _resolve(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db(db_path=None):
    """Create tables if they don't exist."""
    conn = get_connection(db_path)
    with conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS products (
                id          TEXT PRIMARY KEY,
                name        TEXT NOT NULL,
                category    TEXT,
                unit        TEXT,
                notes       TEXT,
                created_at  TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS price_records (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id  TEXT NOT NULL REFERENCES products(id),
                retailer    TEXT NOT NULL,
                price       REAL,
                currency    TEXT DEFAULT 'USD',
                url         TEXT,
                in_stock    INTEGER DEFAULT 1,
                source      TEXT DEFAULT 'scrape',
                scraped_at  TEXT NOT NULL,
                notes       TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_price_product   ON price_records(product_id);
            CREATE INDEX IF NOT EXISTS idx_price_retailer  ON price_records(retailer);
            CREATE INDEX IF NOT EXISTS idx_price_date      ON price_records(scraped_at);

            CREATE TABLE IF NOT EXISTS scrape_log (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                run_at      TEXT NOT NULL,
                product_id  TEXT,
                retailer    TEXT,
                status      TEXT,
                message     TEXT
            );
        """)
    conn.close()


def upsert_product(product_id: str, name: str, category: str = None,
                   unit: str = None, notes: str = None):
    conn = get_connection()
    with conn:
        conn.execute("""
            INSERT INTO products (id, name, category, unit, notes)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name=excluded.name,
                category=excluded.category,
                unit=excluded.unit,
                notes=excluded.notes
        """, (product_id, name, category, unit, notes))
    conn.close()


def insert_price(product_id: str, retailer: str, price: float,
                 url: str = None, in_stock: bool = True,
                 source: str = "scrape", scraped_at: str = None,
                 notes: str = None):
    if scraped_at is None:
        scraped_at = datetime.utcnow().isoformat()
    conn = get_connection()
    with conn:
        conn.execute("""
            INSERT INTO price_records
                (product_id, retailer, price, url, in_stock, source, scraped_at, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (product_id, retailer, price, url, int(in_stock), source, scraped_at, notes))
    conn.close()


def get_price_history(product_id: str = None, product_name_like: str = None,
                      retailer: str = None, source: str = None,
                      since: str = None) -> list:
    conn = get_connection()
    query = """
        SELECT
            p.name, p.category, p.unit,
            pr.retailer, pr.price, pr.currency,
            pr.in_stock, pr.source, pr.scraped_at, pr.url, pr.notes
        FROM price_records pr
        JOIN products p ON p.id = pr.product_id
        WHERE 1=1
    """
    params = []
    if product_id:
        query += " AND pr.product_id = ?"
        params.append(product_id)
    if product_name_like:
        query += " AND p.name LIKE ?"
        params.append(f"%{product_name_like}%")
    if retailer:
        query += " AND pr.retailer = ?"
        params.append(retailer)
    if source:
        query += " AND pr.source = ?"
        params.append(source)
    if since:
        query += " AND pr.scraped_at >= ?"
        params.append(since)
    query += " ORDER BY pr.scraped_at ASC"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_latest_prices() -> list:
    conn = get_connection()
    rows = conn.execute("""
        SELECT
            p.name, p.category, p.unit,
            pr.retailer, pr.price, pr.currency,
            pr.in_stock, pr.source, pr.scraped_at, pr.url
        FROM price_records pr
        JOIN products p ON p.id = pr.product_id
        WHERE pr.id IN (
            SELECT MAX(id)
            FROM price_records
            GROUP BY product_id, retailer
        )
        ORDER BY p.category, p.name, pr.retailer
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def log_scrape(run_at: str, product_id: str, retailer: str,
               status: str, message: str = None):
    conn = get_connection()
    with conn:
        conn.execute("""
            INSERT INTO scrape_log (run_at, product_id, retailer, status, message)
            VALUES (?, ?, ?, ?, ?)
        """, (run_at, product_id, retailer, status, message))
    conn.close()


def price_summary(product_id: str) -> dict:
    conn = get_connection()
    row = conn.execute("""
        SELECT
            COUNT(*) as count,
            MIN(price) as min_price,
            MAX(price) as max_price,
            ROUND(AVG(price), 2) as avg_price,
            MIN(scraped_at) as earliest,
            MAX(scraped_at) as latest
        FROM price_records
        WHERE product_id = ? AND price IS NOT NULL
    """, (product_id,)).fetchone()
    conn.close()
    return dict(row) if row else {}
