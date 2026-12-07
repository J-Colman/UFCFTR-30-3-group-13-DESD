"""
Look after the sandbox database without starting the workers.

Run from the repository root:
    python automation/manage.py status            stock, orders, commission, notices
    python automation/manage.py audit [ORDER_ID]  the audit trail, optionally for one order
    python automation/manage.py set-stock eggs 0  change one product's stock (e.g. to demo
                                                  'Stock changed, re-check' while Review Order is open)
    python automation/manage.py reset             delete everything and rebuild from automation/seed.json

Run `reset` before a demo: it restores stock and moves harvest and best-before dates
relative to today.
"""
import sys

import store
from workers import gbp


def show_status() -> None:
    print(f"Database: {store.db_path()}\n")
    print("Products")
    for p in store.list_products():
        allergens = ", ".join(p["allergens"]) or "none"
        flag = store.not_sellable_reason(p)
        print(f'  {p["productId"]:<13} {p["name"]:<30} {p["category"]:<22} {gbp(p["unitPrice"]):>6}  '
              f'stock {p["stock"]:>3}  best before {p["bestBefore"]}  allergens: {allergens}'
              f'{"  [" + flag + "]" if flag else ""}')

    rows = store._read("SELECT order_id, status, total_amount, revision, failure_reason FROM orders ORDER BY created_at")
    print("\nOrders")
    for r in rows:
        extra = f' ({r["failure_reason"]})' if r["failure_reason"] else ""
        print(f'  {r["order_id"]:<24} {r["status"]:<16}{extra} {gbp(r["total_amount"]):>8}  revision {r["revision"]}')
    if not rows:
        print("  none yet")

    entries = store.ledger()
    print("\nCommission ledger (5%)")
    for e in entries:
        print(f'  {e["order_id"]:<24} {e["producer_name"]:<18} value {gbp(e["order_value"]):>8}  '
              f'commission {gbp(e["commission"]):>6}  producer {gbp(e["producer_amount"]):>8}')
    if entries:
        print(f'  total commission: {gbp(sum(e["commission"] for e in entries))}')
    else:
        print("  none yet")

    notices = store.notifications()
    print("\nSimulated notices (queued, never sent)")
    for n in notices:
        print(f'  {n["created_at"]}  {n["kind"]:<20} to {n["recipient"]}  [{n["status"]}]')
    if not notices:
        print("  none yet")


def show_audit(order_id: str | None) -> None:
    for e in store.audit_trail(order_id):
        rev = f' r{e["order_revision"]}' if e["order_revision"] else ""
        print(f'{e["at"]}  {e["event"]:<24} {e["detail"]}{rev}')


def main(argv: list[str]) -> None:
    command = argv[1] if len(argv) > 1 else "status"
    if command == "status":
        show_status()
    elif command == "audit":
        show_audit(argv[2] if len(argv) > 2 else None)
    elif command == "set-stock" and len(argv) == 4:
        store.set_stock(argv[2], int(argv[3]))
        print(f"{argv[2]} stock set to {argv[3]}")
    elif command == "reset":
        store.reset()
        print("Database rebuilt from seed.json")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv)
