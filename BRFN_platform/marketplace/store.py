"""Marketplace data (sandbox). Kept in marketplace/data/store.json so stock, accounts, orders,
notifications and the commission ledger survive restarts. `python main.py --reset-data` restores the seed."""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import threading

DATA = pathlib.Path(__file__).resolve().parent / "data"
SEED, STORE = DATA / "seed.json", DATA / "store.json"
_lock = threading.RLock()


def hash_password(password: str) -> str:
    return hashlib.sha256(f"brfn-demo-salt:{password}".encode()).hexdigest()


def reset() -> None:
    seed = json.loads(SEED.read_text())
    seed.update({"orders": {}, "reservations": {}, "outbox": [], "ledger": []})
    STORE.write_text(json.dumps(seed, indent=2))


def _load() -> dict:
    if not STORE.exists():
        reset()
    return json.loads(STORE.read_text())


class Tx:
    """with Tx() as db: ... -> read-modify-write under one lock."""

    def __enter__(self) -> dict:
        _lock.acquire()
        self.db = _load()
        return self.db

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None:
                STORE.write_text(json.dumps(self.db, indent=2))
        finally:
            _lock.release()


def snapshot() -> dict:
    with _lock:
        return copy.deepcopy(_load())


def products() -> dict:
    return {p["productId"]: p for p in snapshot()["products"]}


def producers() -> dict:
    return {p["producerId"]: p for p in snapshot()["producers"]}
