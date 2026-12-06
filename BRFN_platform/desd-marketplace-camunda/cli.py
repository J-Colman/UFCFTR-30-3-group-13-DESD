"""Helper commands (Camunda 8 REST API v2 via camunda-orchestration-sdk).

    python cli.py deploy                          # forms + DMN + 3 BPMN, one deployment
    python cli.py start                           # F1 as logged-in Alice with a demo basket
    python cli.py start --guest                   # not logged in -> Authenticate Customer
    python cli.py start --basket PR003:1,PR007:5  # basket with unavailable items
    python cli.py start --no-open                 # start without opening Operate/Tasklist in the browser
    python cli.py status                          # stock, orders, commission, outbox, audit
    python cli.py reset-data                      # restore sandbox stock, clear orders
    python cli.py set-stock PR007 0               # simulate another sale (Stock changed demo)
"""
import argparse
import asyncio
import os
import re
import webbrowser

from camunda_orchestration_sdk import CamundaAsyncClient, ProcessCreationById
from dotenv import load_dotenv

from marketplace.config import DB_PATH, PROJECT, resource_files
from marketplace.store import Store

try:  # camunda-orchestration-sdk 10.2+
    from camunda_orchestration_sdk import ProcessInstanceCreationInstructionBaseVariables as StartVariables
except ImportError:  # 10.0 / 10.1
    from camunda_orchestration_sdk import ProcessInstanceCreationInstructionByIdVariables as StartVariables

F1_PROCESS_ID = "process-f1-checkout"
DEFAULT_BASKET = "PR001:2,PR005:1,PR007:1"


def camunda_web_urls() -> tuple[str, str]:
    """Return (operate_url, tasklist_url) for the cluster in CAMUNDA_REST_ADDRESS.

    Works for Camunda SaaS (https://<region>.zeebe.camunda.io/<cluster-id>/v2)
    and for a local Camunda 8 Run cluster (http://localhost:8080/v2).
    """
    rest = os.getenv("CAMUNDA_REST_ADDRESS", "http://localhost:8080/v2").rstrip("/")
    m = re.match(r"https://([^.]+)\.zeebe\.camunda\.io/([^/]+)", rest)
    if m:  # Camunda SaaS (uni account)
        region, cluster = m.groups()
        return (f"https://{region}.operate.camunda.io/{cluster}",
                f"https://{region}.tasklist.camunda.io/{cluster}")
    base = rest.removesuffix("/v2")  # local Camunda 8 Run
    return f"{base}/operate", f"{base}/tasklist"


def parse_basket(text: str) -> list[dict]:
    basket = []
    for part in filter(None, text.split(",")):
        pid, _, qty = part.partition(":")
        basket.append({"productId": pid.strip(), "quantity": int(qty or 1)})
    return basket


def start_variables(store: Store, basket: list[dict], guest: bool, customer_email: str) -> dict:
    variables = {"basket": basket, "loggedIn": False}
    if not guest:
        with store.tx() as tx:
            customer = tx.get("customers", customer_email)
        if not customer:
            raise SystemExit(f"Unknown customer {customer_email}")
        variables.update(loggedIn=True, customerId=customer["customerId"], customerName=customer["name"],
                         customerEmail=customer["email"])
    return variables


async def deploy() -> None:
    files = resource_files()
    async with CamundaAsyncClient() as client:
        result = await client.deploy_resources_from_files(files)
    print(f"Deployed {len(files)} resources:")
    for f in files:
        print("  -", f.relative_to(PROJECT))
    print(f"Deployment key: {getattr(result, 'deployment_key', '?')}")


async def start(args) -> None:
    store = Store(DB_PATH)
    store.seed()
    variables = start_variables(store, parse_basket(args.basket), args.guest, args.customer)
    async with CamundaAsyncClient() as client:
        result = await client.create_process_instance(data=ProcessCreationById(
            process_definition_id=F1_PROCESS_ID, variables=StartVariables.from_dict(variables)))
    print(f"Started {F1_PROCESS_ID}: process instance {result.process_instance_key}")
    print(f"Basket: {variables['basket']}  logged in: {variables['loggedIn']}")

    operate, tasklist = camunda_web_urls()
    instance_url = f"{operate}/processes/{result.process_instance_key}"
    print(f"Diagram (Operate): {instance_url}")
    print(f"Tasklist: {tasklist}  -> complete 'Browse Products'")
    if not args.no_open:
        webbrowser.open(instance_url)
        webbrowser.open(tasklist)


def status() -> None:
    store = Store(DB_PATH)
    store.seed()
    with store.tx() as tx:
        print("STOCK")
        for p in tx.all("products"):
            print(f"  {p['productId']} {p['name']:<28} {p['stock']:>4}")
        print("ORDERS")
        for o in tx.all("orders"):
            print(f"  {o['orderId']:<26} {o['status']:<16} total £{o.get('orderTotal')}")
        print("COMMISSION LEDGER")
        for c in tx.all("commission_ledger"):
            print(f"  {c['orderId']:<26} {c['producerName']:<22} commission £{c['commission']:.2f} "
                  f"producer £{c['producerAmount']:.2f}")
    print("OUTBOX (latest 10)")
    for row in store.query("SELECT at, channel, recipient, subject FROM outbox ORDER BY seq DESC LIMIT 10"):
        print("  ", " | ".join(row))
    print("AUDIT (latest 15)")
    for row in store.query("SELECT at, process_instance_key, job_type, outcome, detail FROM audit_log "
                           "ORDER BY seq DESC LIMIT 15"):
        print("  ", " | ".join(str(c) for c in row))


def main() -> None:
    load_dotenv()
    os.environ.setdefault("CAMUNDA_REST_ADDRESS_EXACT", "true")
    parser = argparse.ArgumentParser(prog="cli.py")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("deploy")
    s = sub.add_parser("start")
    s.add_argument("--guest", action="store_true", help="start not logged in (runs Authenticate Customer)")
    s.add_argument("--customer", default="alice@example.com")
    s.add_argument("--basket", default=DEFAULT_BASKET, help="productId:qty,... (see marketplace/data/seed.json)")
    s.add_argument("--no-open", action="store_true", help="don't open Operate/Tasklist in the browser")
    sub.add_parser("status")
    sub.add_parser("reset-data")
    st = sub.add_parser("set-stock")
    st.add_argument("product_id")
    st.add_argument("quantity", type=int)
    args = parser.parse_args()

    if args.cmd == "deploy":
        asyncio.run(deploy())
    elif args.cmd == "start":
        asyncio.run(start(args))
    elif args.cmd == "status":
        status()
    elif args.cmd == "reset-data":
        Store(DB_PATH).seed(reset=True)
        print("Sandbox data reset")
    elif args.cmd == "set-stock":
        store = Store(DB_PATH)
        store.seed()
        with store.tx() as tx:
            product = tx.get("products", args.product_id)
            if not product:
                raise SystemExit(f"Unknown product {args.product_id}")
            product["stock"] = args.quantity
            tx.put("products", args.product_id, product)
        print(f"{args.product_id} stock set to {args.quantity}")


if __name__ == "__main__":
    main()