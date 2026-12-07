"""
SQLite data store for the BRFN marketplace workers.

Replaces the in-memory catalogue: stock, orders, payments, the commission ledger,
simulated notifications and the audit trail now survive a worker restart.
The database file is automation/data/marketplace.db (git-ignored). It is created
from automation/seed.json the first time it is used, and rebuilt by
`python automation/manage.py reset`.

Every order carries a revision number. Each change to an order increases it by one,
and the audit trail records which revision each event produced, so the history of
an order can be followed step by step (e.g. created r1 -> split r2 -> paid r3 ...).

All money is in pence (integers). No real customer or payment data is ever stored:
passwords are salted PBKDF2 hashes and only masked card numbers are kept.
In Task 2 this module is replaced by Django models on Postgres.
"""
import base64
import hashlib
import hmac
import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"       # database lives here (git-ignored)
SEED_FILE = Path(__file__).resolve().parent / "seed.json"  # committed starting data
CATEGORY_ORDER = ["Vegetables", "Dairy", "Bakery", "Preserves", "Seasonal specialities"]
DELIVERY_FEE = 350  # pence, charged per producer that delivers
PBKDF2_ITERATIONS = 120_000

_init_lock = threading.Lock()
_initialised_path: str | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS producers (
    producer_id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL, town TEXT,
    postcode TEXT, miles_from_centre REAL, offers_delivery INTEGER NOT NULL, description TEXT);
CREATE TABLE IF NOT EXISTS products (
    product_id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
    producer_id TEXT NOT NULL REFERENCES producers(producer_id),
    unit_price INTEGER NOT NULL, stock INTEGER NOT NULL CHECK (stock >= 0),
    organic INTEGER NOT NULL, allergens TEXT NOT NULL,
    harvest_date TEXT, best_before TEXT, available_from TEXT, available_to TEXT, storage TEXT);
CREATE TABLE IF NOT EXISTS accounts (
    email TEXT PRIMARY KEY, customer_id TEXT UNIQUE NOT NULL, name TEXT,
    password_salt TEXT NOT NULL, password_hash TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reservations (
    reservation_id TEXT PRIMARY KEY, status TEXT NOT NULL, lines TEXT NOT NULL,
    reason TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY, status TEXT NOT NULL, customer_id TEXT, reservation_id TEXT,
    delivery_choice TEXT, total_amount INTEGER, basket TEXT, producer_orders TEXT,
    transaction_id TEXT, failure_reason TEXT, revision INTEGER NOT NULL,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS payments (
    order_id TEXT PRIMARY KEY, status TEXT, transaction_id TEXT, amount INTEGER,
    masked_card TEXT, outage_calls INTEGER NOT NULL DEFAULT 0, attempts TEXT NOT NULL,
    approved_at TEXT);
CREATE TABLE IF NOT EXISTS commission_ledger (
    order_id TEXT NOT NULL, producer_id TEXT NOT NULL, producer_name TEXT,
    order_value INTEGER NOT NULL, commission INTEGER NOT NULL, producer_amount INTEGER NOT NULL,
    recorded_at TEXT NOT NULL, PRIMARY KEY (order_id, producer_id));
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, recipient TEXT NOT NULL,
    kind TEXT NOT NULL, status TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL,
    UNIQUE (order_id, recipient, kind));
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, process_instance TEXT,
    element TEXT, event TEXT NOT NULL, detail TEXT, order_id TEXT, order_revision INTEGER);
"""

TABLES = ("audit", "notifications", "commission_ledger", "payments", "orders",
          "reservations", "accounts", "products", "producers")


class StockShortError(Exception):
    """Raised by reserve() when some lines cannot be reserved; .short lists the product ids."""

    def __init__(self, short: list[str]):
        super().__init__(", ".join(short))
        self.short = short


# ---------------------------------------------------------------------------
# Connection handling
# ---------------------------------------------------------------------------

def db_path() -> str:
    return os.getenv("BRFN_DB_PATH") or str(DATA_DIR / "marketplace.db")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _connect() -> sqlite3.Connection:
    # One short-lived connection per call: the SDK runs each job worker in its own
    # thread, and SQLite connections must not be shared between threads.
    conn = sqlite3.connect(db_path(), timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def transaction():
    """BEGIN IMMEDIATE ... COMMIT: takes the write lock up front, so two workers can
    never both reserve the last item."""
    _ensure_initialised()
    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def _read(sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    _ensure_initialised()
    conn = _connect()
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def init() -> str:
    """Create (and seed, if new) the database. Returns its path."""
    _ensure_initialised()
    return db_path()


def _ensure_initialised() -> None:
    global _initialised_path
    path = db_path()
    if _initialised_path == path:
        return
    with _init_lock:
        if _initialised_path == path:
            return
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        conn = _connect()
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            # A database made by an older version of this file lacks the newer columns:
            # rebuild it from the seed rather than fail half-way through a demo.
            columns = {r[1] for r in conn.execute("PRAGMA table_info(products)")}
            if columns and "storage" not in columns:
                for table in TABLES:
                    conn.execute(f"DROP TABLE IF EXISTS {table}")
            conn.executescript(SCHEMA)
            empty = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0
        finally:
            conn.close()
        _initialised_path = path
        if empty:
            _seed()


def _seed() -> None:
    seed = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    today = date.today()
    with transaction() as conn:
        for p in seed["producers"]:
            conn.execute("INSERT INTO producers VALUES (?,?,?,?,?,?,?,?)",
                         (p["producerId"], p["name"], p["email"], p.get("town"), p.get("postcode"),
                          p.get("milesFromCentre"), int(p["offersDelivery"]), p.get("description")))
        for p in seed["products"]:
            conn.execute(
                "INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (p["productId"], p["name"], p["category"], p["producerId"], p["unitPrice"], p["stock"],
                 int(p["organic"]), json.dumps(p["allergens"]),
                 (today - timedelta(days=p["harvestedDaysAgo"])).isoformat(),
                 (today + timedelta(days=p["bestBeforeDays"])).isoformat(),
                 (today - timedelta(days=p["seasonFromDaysAgo"])).isoformat(),
                 (today + timedelta(days=p["seasonToDays"])).isoformat(),
                 p.get("storage")))
        for a in seed["accounts"]:
            _insert_account(conn, a["email"], a["password"], a["name"], a["customerId"])


def reset() -> None:
    """Delete everything and rebuild from seed.json (stock, orders, payments, audit...)."""
    _ensure_initialised()
    conn = _connect()
    try:
        for table in TABLES:
            conn.execute(f"DELETE FROM {table}")
        conn.execute("DELETE FROM sqlite_sequence")
    finally:
        conn.close()
    _seed()


# ---------------------------------------------------------------------------
# Accounts (passwords are never stored in plain text)
# ---------------------------------------------------------------------------

def hash_password(password: str, salt: bytes | None = None) -> tuple[str, str]:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", (password or "").encode(), salt, PBKDF2_ITERATIONS)
    return base64.b64encode(salt).decode(), base64.b64encode(digest).decode()


def password_matches(account: dict, password: str) -> bool:
    _, digest = hash_password(password, base64.b64decode(account["passwordSalt"]))
    return hmac.compare_digest(digest, account["passwordHash"])


def _insert_account(conn, email, password, name, customer_id=None) -> dict:
    if customer_id is None:
        count = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
        customer_id = f"CUST-{count + 1:04d}"
    salt, digest = hash_password(password)
    conn.execute("INSERT INTO accounts VALUES (?,?,?,?,?,?)",
                 (email, customer_id, name, salt, digest, now_iso()))
    return {"email": email, "customerId": customer_id, "name": name,
            "passwordSalt": salt, "passwordHash": digest}


def get_account(email: str) -> dict | None:
    rows = _read("SELECT * FROM accounts WHERE email = ?", (email,))
    if not rows:
        return None
    r = rows[0]
    return {"email": r["email"], "customerId": r["customer_id"], "name": r["name"],
            "passwordSalt": r["password_salt"], "passwordHash": r["password_hash"]}


def add_account(email: str, password: str, name: str) -> dict:
    with transaction() as conn:
        return _insert_account(conn, email, password, name)


# ---------------------------------------------------------------------------
# Catalogue
# ---------------------------------------------------------------------------

def _product(r: sqlite3.Row) -> dict:
    return {"productId": r["product_id"], "name": r["name"], "category": r["category"],
            "producerId": r["producer_id"], "unitPrice": r["unit_price"], "stock": r["stock"],
            "organic": bool(r["organic"]), "allergens": json.loads(r["allergens"]),
            "harvestDate": r["harvest_date"], "bestBefore": r["best_before"],
            "availableFrom": r["available_from"], "availableTo": r["available_to"],
            "storage": r["storage"]}


def get_product(product_id: str) -> dict | None:
    rows = _read("SELECT * FROM products WHERE product_id = ?", (product_id,))
    return _product(rows[0]) if rows else None


def list_products() -> list[dict]:
    """All products, grouped in the case study's category order, then by name."""
    products = [_product(r) for r in _read("SELECT * FROM products ORDER BY name")]
    rank = {c: i for i, c in enumerate(CATEGORY_ORDER)}
    return sorted(products, key=lambda p: (rank.get(p["category"], len(rank)), p["name"]))


def get_producer(producer_id: str) -> dict | None:
    rows = _read("SELECT * FROM producers WHERE producer_id = ?", (producer_id,))
    if not rows:
        return None
    r = rows[0]
    return {"producerId": r["producer_id"], "name": r["name"], "email": r["email"],
            "town": r["town"], "postcode": r["postcode"], "milesFromCentre": r["miles_from_centre"],
            "offersDelivery": bool(r["offers_delivery"])}


def not_sellable_reason(product: dict, on: date | None = None) -> str | None:
    """None if the product can be sold today, otherwise why not (season / best-before)."""
    on = (on or date.today()).isoformat()
    if product["availableFrom"] and on < product["availableFrom"]:
        return "not in season yet"
    if product["availableTo"] and on > product["availableTo"]:
        return "out of season"
    if product["bestBefore"] and on > product["bestBefore"]:
        return "past its best-before date"
    return None


def set_stock(product_id: str, stock: int) -> None:
    with transaction() as conn:
        conn.execute("UPDATE products SET stock = ? WHERE product_id = ?", (stock, product_id))


# ---------------------------------------------------------------------------
# Reservations (all-or-nothing)
# ---------------------------------------------------------------------------

def reserve(reservation_id: str, lines: list[dict]) -> bool:
    """Take every line out of stock in one transaction. Returns False if this reservation
    already exists (a retried job). Raises StockShortError if any line is short."""
    with transaction() as conn:
        if conn.execute("SELECT 1 FROM reservations WHERE reservation_id = ? AND status = 'RESERVED'",
                        (reservation_id,)).fetchone():
            return False
        short = []
        for line in lines:
            row = conn.execute("SELECT stock FROM products WHERE product_id = ?",
                               (line["productId"],)).fetchone()
            if row is None or row["stock"] < int(line["quantity"]):
                short.append(line["productId"])
        if short:
            raise StockShortError(short)
        for line in lines:
            conn.execute("UPDATE products SET stock = stock - ? WHERE product_id = ?",
                         (int(line["quantity"]), line["productId"]))
        ts = now_iso()
        conn.execute("INSERT OR REPLACE INTO reservations VALUES (?,?,?,?,?,?)",
                     (reservation_id, "RESERVED", json.dumps(lines), None, ts, ts))
        return True


def get_reservation(reservation_id: str) -> dict | None:
    rows = _read("SELECT * FROM reservations WHERE reservation_id = ?", (reservation_id or "",))
    if not rows:
        return None
    r = rows[0]
    return {"reservationId": r["reservation_id"], "status": r["status"],
            "lines": json.loads(r["lines"]), "reason": r["reason"]}


def commit_reservation(reservation_id: str) -> bool:
    with transaction() as conn:
        cur = conn.execute("UPDATE reservations SET status = 'COMMITTED', updated_at = ? "
                           "WHERE reservation_id = ? AND status = 'RESERVED'",
                           (now_iso(), reservation_id or ""))
        return cur.rowcount == 1


def release_reservation(reservation_id: str, reason: str) -> bool:
    """Put the stock back. Returns False if there was nothing reserved (already released)."""
    with transaction() as conn:
        row = conn.execute("SELECT lines FROM reservations WHERE reservation_id = ? AND status = 'RESERVED'",
                           (reservation_id or "",)).fetchone()
        if row is None:
            return False
        for line in json.loads(row["lines"]):
            conn.execute("UPDATE products SET stock = stock + ? WHERE product_id = ?",
                         (int(line["quantity"]), line["productId"]))
        conn.execute("UPDATE reservations SET status = 'RELEASED', reason = ?, updated_at = ? "
                     "WHERE reservation_id = ?", (reason, now_iso(), reservation_id))
        return True


# ---------------------------------------------------------------------------
# Orders (every change bumps the revision)
# ---------------------------------------------------------------------------

_ORDER_COLUMNS = {"status": "status", "customerId": "customer_id", "reservationId": "reservation_id",
                  "deliveryChoice": "delivery_choice", "totalAmount": "total_amount",
                  "basket": "basket", "producerOrders": "producer_orders",
                  "transactionId": "transaction_id", "failureReason": "failure_reason"}
_JSON_FIELDS = {"basket", "producerOrders"}


def create_order(order_id: str, **fields) -> int:
    """Create the order at revision 1. If it already exists (retried job), return its revision."""
    with transaction() as conn:
        row = conn.execute("SELECT revision FROM orders WHERE order_id = ?", (order_id,)).fetchone()
        if row:
            return row["revision"]
        values = {col: None for col in _ORDER_COLUMNS.values()}
        for key, value in fields.items():
            values[_ORDER_COLUMNS[key]] = json.dumps(value) if key in _JSON_FIELDS else value
        ts = now_iso()
        conn.execute(
            "INSERT INTO orders (order_id, status, customer_id, reservation_id, delivery_choice, "
            "total_amount, basket, producer_orders, transaction_id, failure_reason, revision, "
            "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,1,?,?)",
            (order_id, values["status"] or "PENDING_PAYMENT", values["customer_id"], values["reservation_id"],
             values["delivery_choice"], values["total_amount"], values["basket"], values["producer_orders"],
             values["transaction_id"], values["failure_reason"], ts, ts))
        return 1


def update_order(order_id: str, **fields) -> int | None:
    """Apply the changes and increase the revision by one. Returns the new revision,
    or None if the order does not exist."""
    sets = ", ".join(f"{_ORDER_COLUMNS[k]} = ?" for k in fields)
    params = [json.dumps(v) if k in _JSON_FIELDS else v for k, v in fields.items()]
    with transaction() as conn:
        cur = conn.execute(f"UPDATE orders SET {sets}, revision = revision + 1, updated_at = ? "
                           "WHERE order_id = ?", (*params, now_iso(), order_id))
        if cur.rowcount == 0:
            return None
        return conn.execute("SELECT revision FROM orders WHERE order_id = ?", (order_id,)).fetchone()[0]


def get_order(order_id: str) -> dict | None:
    rows = _read("SELECT * FROM orders WHERE order_id = ?", (order_id or "",))
    if not rows:
        return None
    r = rows[0]
    order = {key: r[col] for key, col in _ORDER_COLUMNS.items()}
    for key in _JSON_FIELDS:
        order[key] = json.loads(order[key]) if order[key] else None
    order.update(orderId=r["order_id"], revision=r["revision"], createdAt=r["created_at"])
    return order


# ---------------------------------------------------------------------------
# Payments (masked card only)
# ---------------------------------------------------------------------------

def get_payment(order_id: str) -> dict:
    rows = _read("SELECT * FROM payments WHERE order_id = ?", (order_id,))
    if not rows:
        return {"orderId": order_id, "status": None, "transactionId": None, "amount": None,
                "maskedCard": None, "outageCalls": 0, "attempts": [], "approvedAt": None}
    r = rows[0]
    return {"orderId": r["order_id"], "status": r["status"], "transactionId": r["transaction_id"],
            "amount": r["amount"], "maskedCard": r["masked_card"], "outageCalls": r["outage_calls"],
            "attempts": json.loads(r["attempts"]), "approvedAt": r["approved_at"]}


def save_payment(p: dict) -> None:
    with transaction() as conn:
        conn.execute("INSERT OR REPLACE INTO payments VALUES (?,?,?,?,?,?,?,?)",
                     (p["orderId"], p["status"], p["transactionId"], p["amount"], p["maskedCard"],
                      p["outageCalls"], json.dumps(p["attempts"]), p["approvedAt"]))


# ---------------------------------------------------------------------------
# Commission ledger, simulated notifications, audit trail
# ---------------------------------------------------------------------------

def record_commission(order_id: str, producer_id: str, producer_name: str,
                      order_value: int, commission: int) -> bool:
    """One entry per order and producer; a retried job writes nothing twice."""
    with transaction() as conn:
        cur = conn.execute("INSERT OR IGNORE INTO commission_ledger VALUES (?,?,?,?,?,?,?)",
                           (order_id, producer_id, producer_name, order_value, commission,
                            order_value - commission, now_iso()))
        return cur.rowcount == 1


def ledger() -> list[dict]:
    return [dict(r) for r in _read("SELECT * FROM commission_ledger ORDER BY recorded_at")]


def queue_notification(order_id: str, recipient: str, kind: str, body: str) -> bool:
    """Records a SIMULATED notice. Nothing is sent: status QUEUED_SIMULATED is not proof
    that anyone received or read it."""
    with transaction() as conn:
        cur = conn.execute("INSERT OR IGNORE INTO notifications (order_id, recipient, kind, status, body, "
                           "created_at) VALUES (?,?,?,?,?,?)",
                           (order_id, recipient, kind, "QUEUED_SIMULATED", body, now_iso()))
        return cur.rowcount == 1


def notifications() -> list[dict]:
    return [dict(r) for r in _read("SELECT * FROM notifications ORDER BY id")]


def add_audit(process_instance: str, element: str, event: str, detail: str = "",
              order_id: str | None = None, order_revision: int | None = None) -> None:
    with transaction() as conn:
        conn.execute("INSERT INTO audit (at, process_instance, element, event, detail, order_id, "
                     "order_revision) VALUES (?,?,?,?,?,?,?)",
                     (now_iso(), process_instance, element, event, detail, order_id, order_revision))


def audit_trail(order_id: str | None = None) -> list[dict]:
    if order_id:
        rows = _read("SELECT * FROM audit WHERE order_id = ? ORDER BY id", (order_id,))
    else:
        rows = _read("SELECT * FROM audit ORDER BY id")
    return [dict(r) for r in rows]
