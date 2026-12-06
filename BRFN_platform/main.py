
"""BRFN marketplace on Camunda 8.10+ - run everything from here (VS Code: press F5).

Deploys the models in models/ (F1 checkout, F2 payment, Authenticate Customer
sub-process, delivery-options DMN and all forms), then runs the job workers for every
service task and watches Tasklist so this terminal shows each customer step.

    python main.py                       deploy models + forms, start workers, open Tasklist and Operate
    python main.py --start alice         ...and start an order as Alice (or bob, or guest)
    python main.py --no-deploy           only run the workers
    python main.py --no-open             do not open the browser
    python main.py --reset-data          restore stock, accounts and orders from marketplace/data/seed.json
    python main.py --cancel-all          cancel every running BRFN order and exit
    python main.py --status              print stock, orders and ledger and exit
    python main.py --hub                 open the Camunda web console (console.camunda.io) and exit

Keep this terminal open while you click through Tasklist: each line shows what Camunda asked the
platform to do (⚙), what the customer is being asked (⏳) and what the customer chose (✔).
"""
from __future__ import annotations

import argparse
import pathlib
import sys
import time
import webbrowser

from marketplace import console, runtime, store
from marketplace.camunda import HUB_URL, Camunda, CamundaError
from marketplace.handlers import JOBS

ROOT = pathlib.Path(__file__).resolve().parent
# Models live in the repo at ../models/camunda (team layout); a models/ folder next to main.py also works.
MODELS = next((d for d in (ROOT / "models", ROOT.parent / "models" / "camunda") if (d / "bpmn").is_dir()),
              ROOT.parent / "models" / "camunda")
# The executable models. strategic-bpmn.bpmn is a descriptive (non-executable) model and is not deployed.
BPMN_FILES = ["bpmn/operational-bpmn-f1-checkout.bpmn", "bpmn/operational-bpmn-f2-payment.bpmn",
              "bpmn/sub-processes/bpmn-authenticate-customer.bpmn"]
PROCESSES = {"process-f1-checkout", "process-f2-payment", "process-auth-customer"}
WHO = {"alice": "alice@example.com", "bob": "bob@example.com", "guest": "guest"}


def resources() -> list[pathlib.Path]:
    # forms and the DMN first, so the processes that link to them deploy cleanly
    return (sorted((MODELS / "forms").glob("*.form")) + sorted((MODELS / "dmn").glob("*.dmn"))
            + [MODELS / f for f in BPMN_FILES])


def deploy(camunda: Camunda) -> None:
    files = resources()
    missing = [f for f in files if not f.exists()]
    if missing or not files:
        raise CamundaError("model files not found: " + ", ".join(str(f) for f in missing or [MODELS]) +
                           " - main.py expects the models in ../models/camunda (bpmn/, dmn/, forms/)")
    deployed = camunda.deploy(files)
    console.banner(f"Deployed {len(files)} files to Camunda:")
    for item in deployed:
        for kind, info in item.items():
            if not info or kind == "decisionRequirements":
                continue
            ident = info.get("processDefinitionId") or info.get("decisionDefinitionId") or info.get("formId") or info.get("resourceName")
            version = info.get("processDefinitionVersion") or info.get("version") or "-"
            console.info(f"   {kind:<20} {ident:<30} v{version}")


def status() -> None:
    db = store.snapshot()
    console.banner("Stock")
    for p in db["products"]:
        console.info(f"   {p['productId']:<10} {p['name']:<28} {p['stock']:>3}", "cyan")
    console.banner("Orders")
    for o in db["orders"].values():
        console.info(f"   {o['orderId']}  {o['customerName']:<14} {o['status']:<16} £{(o.get('total') or 0):.2f}", "cyan")
    console.banner(f"Commission ledger: {len(db['ledger'])} entries, "
                   f"£{sum(e['commission'] for e in db['ledger']):.2f} pending weekly settlement")
    console.banner(f"Notification outbox: {len(db['outbox'])} message(s)")


def cancel_all(camunda: Camunda) -> None:
    n = 0
    for pi in camunda.search("process-instances", {"state": "ACTIVE"}, limit=500):
        if pi.get("processDefinitionId") in PROCESSES and not pi.get("parentProcessInstanceKey"):
            camunda.cancel_process(pi["processInstanceKey"])
            n += 1
    # nothing is running any more, so stock held for unfinished orders goes back on sale
    with store.Tx() as db:
        prods = {p["productId"]: p for p in db["products"]}
        released = 0
        for lines in db["reservations"].values():
            for l in lines:
                prods[l["productId"]]["stock"] += l["quantity"]
                released += 1
        db["reservations"] = {}
    console.banner(f"Cancelled {n} running order(s); {released} reserved stock line(s) returned to stock.")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", choices=sorted(WHO), help="start an order for this demo customer")
    ap.add_argument("--no-deploy", action="store_true")
    ap.add_argument("--no-open", action="store_true")
    ap.add_argument("--reset-data", action="store_true")
    ap.add_argument("--cancel-all", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--hub", action="store_true", help="open the Camunda web console (SaaS) in the browser")
    args = ap.parse_args()

    if args.reset_data:
        store.reset()
        console.banner("Data reset from marketplace/data/seed.json (stock, accounts, orders, ledger).")
    if args.status:
        status()
        return 0
    if args.hub:
        console.banner(f"Opening {HUB_URL}")
        webbrowser.open(HUB_URL)
        return 0

    camunda = Camunda()
    try:
        topo = camunda.topology()
    except Exception as exc:
        console.info(f"Cannot reach Camunda at {camunda.base}: {exc}", "red")
        if camunda.saas:
            console.info("Check CAMUNDA_REST_ADDRESS, CAMUNDA_CLIENT_ID and CAMUNDA_CLIENT_SECRET in .env (cluster awake? credentials for this cluster?).", "red")
        else:
            console.info("Start Camunda 8 Run first (./start.sh in the camunda folder) or fix CAMUNDA_REST_ADDRESS in .env.", "red")
        return 1
    where = "SaaS cluster" if camunda.saas else "local Camunda"
    console.banner(f"Connected to {where} {topo.get('gatewayVersion', '?')} at {camunda.base}")

    if args.cancel_all:
        cancel_all(camunda)
        return 0
    if not args.no_deploy:
        try:
            deploy(camunda)
        except CamundaError as exc:
            console.info(f"Deployment rejected: {exc}", "red")
            return 1

    stop = runtime.start(camunda)
    console.banner(f"Workers running for {len(JOBS)} job types · watching Tasklist for customer steps")
    tasklist, operate = camunda.tasklist, camunda.operate
    console.info(f"   Tasklist: {tasklist}   (Processes → 'process-f1-checkout' → Start process)", "green")
    console.info(f"   Operate:  {operate}   " + ("(your Camunda login)" if camunda.saas else "(login demo / demo)"), "green")
    if camunda.saas:
        console.info(f"   Console:  {HUB_URL}", "green")
    console.info("   Press Ctrl+C to stop.\n")

    if args.start:
        pi = camunda.start_process("process-f1-checkout", {"sessionEmail": WHO[args.start]})
        console.line("F1", pi["processInstanceKey"], "▶", "Order started", f"as {args.start} - open Tasklist → Tasks")
        console.info(f"   Follow it live: {operate}/processes/{pi['processInstanceKey']}", "green")
    if not args.no_open:
        webbrowser.open(tasklist)
        webbrowser.open(operate)

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop.set()
        console.banner("\nWorkers stopped. Orders waiting in Tasklist stay there until you run main.py again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
