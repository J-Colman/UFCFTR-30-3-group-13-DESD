"""Transactional data store for the sandbox marketplace (SQLite, standard library only).

* ``documents`` - JSON documents by collection (products, producers, customers,
  reservations, orders, payments, commission_ledger, sandbox).
* ``audit_log`` - one row per job handled (who/what/when, no personal data).
* ``outbox``    - e-mails / producer notifications the platform "sends".

Every write runs inside ``BEGIN IMMEDIATE`` so parallel jobs (for example the
four parallel branches at the end of F2) cannot corrupt stock or the ledger.
"""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    collection TEXT NOT NULL,
    id TEXT NOT NULL,
    body TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (collection, id)
);
CREATE TABLE IF NOT EXISTS audit_log (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    process_instance_key TEXT,
    bpmn_process_id TEXT,
    element_id TEXT,
    job_type TEXT,
    outcome TEXT,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS outbox (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    channel TEXT NOT NULL,
    recipient TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    dedupe_key TEXT UNIQUE
);
"""

SEED_FILE = os.path.join(os.path.dirname(__file__), "data", "seed.json")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Tx:
    def __init__(self, con):
        self.con = con

    def get(self, collection, id, default=None):
        row = self.con.execute("SELECT body FROM documents WHERE collection=? AND id=?",
                               (collection, str(id))).fetchone()
        return json.loads(row[0]) if row else default

    def put(self, collection, id, doc):
        self.con.execute(
            "INSERT INTO documents(collection,id,body,updated_at) VALUES(?,?,?,?) "
            "ON CONFLICT(collection,id) DO UPDATE SET body=excluded.body, updated_at=excluded.updated_at",
            (collection, str(id), json.dumps(doc), now_iso()))
        return doc

    def all(self, collection):
        rows = self.con.execute("SELECT body FROM documents WHERE collection=? ORDER BY id", (collection,))
        return [json.loads(r[0]) for r in rows]

    def send(self, channel, recipient, subject, body, dedupe_key):
        """Write to the outbox once per dedupe_key (idempotent when a job is retried)."""
        self.con.execute(
            "INSERT OR IGNORE INTO outbox(at,channel,recipient,subject,body,dedupe_key) VALUES(?,?,?,?,?,?)",
            (now_iso(), channel, recipient, subject, body, dedupe_key))


class Store:
    def __init__(self, db_path):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        con = self._connect()
        try:
            con.executescript(SCHEMA)
        finally:
            con.close()

    def _connect(self):
        con = sqlite3.connect(self.db_path, timeout=30, isolation_level=None)
        con.execute("PRAGMA journal_mode=WAL")
        return con

    @contextmanager
    def tx(self):
        con = self._connect()
        try:
            con.execute("BEGIN IMMEDIATE")
            yield Tx(con)
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
        finally:
            con.close()

    # ------------------------------------------------------------------
    def seed(self, reset=False, seed_file=SEED_FILE):
        with open(seed_file, encoding="utf-8") as fh:
            seed = json.load(fh)
        with self.tx() as tx:
            if not reset and tx.get("meta", "seeded"):
                return False
            if reset:
                tx.con.execute("DELETE FROM documents")
                tx.con.execute("DELETE FROM audit_log")
                tx.con.execute("DELETE FROM outbox")
            for collection, docs in seed.items():
                for id, doc in docs.items():
                    tx.put(collection, id, doc)
            tx.put("meta", "seeded", {"at": now_iso()})
        return True

    def audit(self, ctx, outcome, detail=""):
        with self.tx() as tx:
            tx.con.execute(
                "INSERT INTO audit_log(at,process_instance_key,bpmn_process_id,element_id,job_type,outcome,detail) "
                "VALUES(?,?,?,?,?,?,?)",
                (now_iso(), str(ctx.process_instance_key), ctx.bpmn_process_id, ctx.element_id, ctx.job_type,
                 outcome, detail[:500]))

    def query(self, sql, params=()):
        con = self._connect()
        try:
            return con.execute(sql, params).fetchall()
        finally:
            con.close()
