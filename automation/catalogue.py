<<<<<<< HEAD
"""
Sandbox data store for the BRFN marketplace workers.

Everything lives in memory for as long as main.py runs, so restarting the
workers resets stock, orders and payments (handy for re-running the demo).
In Task 2 this module is replaced by Django models backed by Postgres.

All money is stored in pence (integers) to avoid floating-point rounding.
No real customer or payment data is ever stored here.
"""
import base64
import copy
import hashlib
import hmac
import os

DELIVERY_FEE = 350  # pence, charged per producer that delivers

_SEED_PRODUCERS = {
    "P1": {"producerId": "P1", "name": "Valley Organics", "email": "orders@valley-organics.test",
           "offersDelivery": True},
    "P2": {"producerId": "P2", "name": "Mendip Dairy", "email": "orders@mendip-dairy.test",
           "offersDelivery": False},
    "P3": {"producerId": "P3", "name": "Avon Bakehouse", "email": "orders@avon-bakehouse.test",
           "offersDelivery": True},
}

# productId must match the option values in the add-to-basket form
_SEED_PRODUCTS = {
    "carrots": {"productId": "carrots", "name": "Organic Carrots 1kg", "producerId": "P1",
                "unitPrice": 150, "stock": 10},
    "eggs": {"productId": "eggs", "name": "Free-range Eggs x6", "producerId": "P1",
             "unitPrice": 280, "stock": 1},          # stock 1 so the PARTIAL path is easy to demo
    "cheddar": {"productId": "cheddar", "name": "Mature Cheddar 250g", "producerId": "P2",
                "unitPrice": 450, "stock": 5},
    "milk": {"productId": "milk", "name": "Whole Milk 1L", "producerId": "P2",
             "unitPrice": 120, "stock": 20},
    "sourdough": {"productId": "sourdough", "name": "Sourdough Loaf", "producerId": "P3",
                  "unitPrice": 400, "stock": 8},
}

PRODUCERS: dict[str, dict] = {}
PRODUCTS: dict[str, dict] = {}
ACCOUNTS: dict[str, dict] = {}       # email -> account (password stored as a salted hash)
RESERVATIONS: dict[str, dict] = {}   # reservationId -> {status, lines, reason}
ORDERS: dict[str, dict] = {}         # orderId -> order record
PAYMENTS: dict[str, dict] = {}       # orderId -> payment record (masked card only)
COMMISSION_LEDGER: dict[str, dict] = {}  # "orderId-producerId" -> settlement entry
AUDIT: list[dict] = []               # one entry per business event, no personal data


PBKDF2_ITERATIONS = 120_000

# Sandbox account so login can be demonstrated without signing up first
TEST_ACCOUNT = {"email": "test@example.com", "password": "Password1",
                "customerId": "CUST-0001", "name": "Test Customer"}


def hash_password(password: str, salt: bytes | None = None) -> tuple[str, str]:
    """Return (salt, hash) as base64 strings. Plain-text passwords are never stored."""
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", (password or "").encode(), salt, PBKDF2_ITERATIONS)
    return base64.b64encode(salt).decode(), base64.b64encode(digest).decode()


def password_matches(account: dict, password: str) -> bool:
    salt = base64.b64decode(account["passwordSalt"])
    _, digest = hash_password(password, salt)
    return hmac.compare_digest(digest, account["passwordHash"])


def add_account(email: str, password: str, name: str, customer_id: str | None = None) -> dict:
    salt, digest = hash_password(password)
    account = {"customerId": customer_id or f"CUST-{len(ACCOUNTS) + 1:04d}", "email": email,
               "name": name, "passwordSalt": salt, "passwordHash": digest}
    ACCOUNTS[email] = account
    return account


def reset() -> None:
    """Restore the seed data. Called on import and by the tests."""
    for store in (PRODUCERS, PRODUCTS, ACCOUNTS, RESERVATIONS, ORDERS, PAYMENTS, COMMISSION_LEDGER):
        store.clear()
    AUDIT.clear()
    PRODUCERS.update(copy.deepcopy(_SEED_PRODUCERS))
    PRODUCTS.update(copy.deepcopy(_SEED_PRODUCTS))
    add_account(TEST_ACCOUNT["email"], TEST_ACCOUNT["password"], TEST_ACCOUNT["name"],
                TEST_ACCOUNT["customerId"])


reset()
=======
# TEMP SANDBOX DATA STORE

PRODUCERS = {
    "P1": {"producerId": "P1", "name": "Valley Organics", "email": "orders@valley.test", "offersDelivery": True},
    "P2": {"producerId": "P2", "name": "Mendip Dairy", "email": "orders@mendip.test", "offersDelivery": False},
}
PRODUCTS = {  # unitPrice in pence
    "carrots": {"productId": "carrots", "name": "Organic Carrots 1kg", "producerId": "P1", "unitPrice": 150, "stock": 10},
    "eggs":    {"productId": "eggs",    "name": "Free-range Eggs x6",  "producerId": "P1", "unitPrice": 280, "stock": 1},
    "cheddar": {"productId": "cheddar", "name": "Mature Cheddar 250g", "producerId": "P2", "unitPrice": 450, "stock": 5},
}
RESERVATIONS, PAYMENTS, AUDIT = {}, {}, []
>>>>>>> 2b67fd3045c01d9c51baa3472bb681fddde37b89
