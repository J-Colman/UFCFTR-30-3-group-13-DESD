"""BRFN marketplace on Camunda 8.10+ - run everything from here (VS Code: press F5).

Deploys the models in models/ (F1 checkout, F2 payment, Authenticate Customer
sub-process, delivery-options DMN and all forms), then runs the job workers for every
service task and watches Tasklist so this terminal shows each customer step.

    python main.py                       deploy models + forms, start workers, open Tasklist and Operate (local)
    python main.py --target cloud        same, against the SaaS cluster in .env.cloud
    python main.py --target both         local AND SaaS at the same time, in this one terminal
    python main.py --start alice         ...and start an order as Alice (or bob, or guest)
    python main.py --no-deploy           only run the workers
    python main.py --no-open             do not open the browser
    python main.py --reset-data          restore stock, accounts and orders from marketplace/data/seed.json
    python main.py --cancel-all          cancel every running BRFN order and exit
    python main.py --status              print stock, orders and ledger and exit
    python main.py --hub                 open the Camunda web console (console.camunda.io) and exit

Targets:
    local  -> settings from .env (normally Camunda 8 Run on http://localhost:8080)
    cloud  -> settings from .env.cloud (CAMUNDA_REST_ADDRESS, CAMUNDA_CLIENT_ID, CAMUNDA_CLIENT_SECRET, ...)
              Keep .env.cloud out of git.

Keep this terminal open while you click through Tasklist: each line shows what Camunda asked the
platform to do (⚙), what the customer is being asked (⏳) and what the customer chose (✔).
"""
from __future__ import annotations

import argparse
import contextlib
import os
import pathlib
import sys
import time
import webbrowser
from dataclasses import dataclass

from marketplace import console, runtime, store
from marketplace.camunda import HUB_URL, Camunda, CamundaError
from marketplace.handlers import JOBS

ROOT = pathlib.Path(__file__).resolve().parent
MODELS = ROOT / "models"
CLOUD_ENV = ROOT / ".env.cloud"
# The executable models. strategic-bpmn.bpmn is a descriptive (non-executable) model and is not deployed.
BPMN_FILES = ["bpmn/operational-bpmn-f1-checkout.bpmn", "bpmn/operational-bpmn-f2-payment.bpmn",
              "bpmn/sub-processes/bpmn-authenticate-customer.bpmn"]
PROCESSES = {"process-f1-checkout", "process-f2-payment", "process-auth-customer"}
WHO = {"alice": "alice@example.com", "bob": "bob@example.com", "guest": "guest"}


@dataclass
class Target:
    name: str            # "LOCAL" or "CLOUD", used as a label in the output
    camunda: Camunda


# ── configuration ──────────────────────────────────────────────────────────────

def read_env_file(path: pathlib.Path) -> dict[str, str]:
    """Minimal KEY=VALUE reader (ignores blank lines, comments and 'export ')."""
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.removeprefix("export ").partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


@contextlib.contextmanager
def env_overlay(values: dict[str, str]):
    """Temporarily put `values` into os.environ (used while building the cloud client)."""
    saved = dict(os.environ)
    os.environ.update(values)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)


def build_client(kind: str) -> Camunda:
    if kind == "local":
        return Camunda()
    if not CLOUD_ENV.exists():
        raise CamundaError(f"{CLOUD_ENV.name} not found - create it with CAMUNDA_REST_ADDRESS, "
                           "CAMUNDA_CLIENT_ID and CAMUNDA_CLIENT_SECRET for your SaaS cluster")
    with env_overlay(read_env_file(CLOUD_ENV)):
        client = Camunda()
    if not client.saas:
        raise CamundaError(f"{CLOUD_ENV.name} does not describe a SaaS cluster "
                           "(check CAMUNDA_REST_ADDRESS / client credentials)")
    return client


def connect(kind: str) -> Target | None:
    label = kind.upper()
    try:
        camunda = build_client(kind)
        topo = camunda.topology()
    except CamundaError as exc:
        console.info(f"[{label}] {exc}", "red")
        return None
    except Exception as exc:  # network errors, bad credentials, sleeping cluster ...
        base = getattr(locals().get("camunda"), "base", "?")
        console.info(f"[{label}] Cannot reach Camunda at {base}: {exc}", "red")
        if kind == "cloud":
            console.info(f"[{label}] Check {CLOUD_ENV.name}: cluster awake? credentials for this cluster?", "red")
        else:
            console.info(f"[{label}] Start Camunda 8 Run first (./start.sh in the camunda folder) "
                         "or fix CAMUNDA_REST_ADDRESS in .env.", "red")
        return None
    where = "SaaS cluster" if camunda.saas else "local Camunda"
    console.banner(f"[{label}] Connected to {where} {topo.get('gatewayVersion', '?')} at {camunda.base}")
    return Target(label, camunda)


# ── actions ────────────────────────────────────────────────────────────────────

def resources() -> list[pathlib.Path]:
    # forms and the DMN first, so the processes that link to them deploy cleanly
    return (sorted((MODELS / "forms").glob("*.form")) + sorted((MODELS / "dmn").glob("*.dmn"))
            + [MODELS / f for f in BPMN_FILES])


def deploy(target: Target) -> None:
    files = resources()
    missing = [f for f in files if not f.exists()]
    if missing or not files:
        raise CamundaError("model files not found: " + ", ".join(str(f) for f in missing or [MODELS]) +
                           " - run main.py from the BRFN_platform folder that holds models/")
    deployed = target.camunda.deploy(files)
    console.banner(f"[{target.name}] Deployed {len(files)} files:")
    for item in deployed:
        for kind, info in item.items():
            if not info or kind == "decisionRequirements":
                continue
            ident = (info.get("processDefinitionId") or info.get("decisionDefinitionId")
                     or info.get("formId") or info.get("resourceName"))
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


def cancel_processes(target: Target) -> int:
    n = 0
    for pi in target.camunda.search("process-instances", {"state": "ACTIVE"}, limit=500):
        if pi.get("processDefinitionId") in PROCESSES and not pi.get("parentProcessInstanceKey"):
            target.camunda.cancel_process(pi["processInstanceKey"])
            n += 1
    console.banner(f"[{target.name}] Cancelled {n} running order(s).")
    return n


def release_reservations() -> None:
    # nothing is running any more, so stock held for unfinished orders goes back on sale
    with store.Tx() as db:
        prods = {p["productId"]: p for p in db["products"]}
        released = 0
        for lines in db["reservations"].values():
            for line in lines:
                prods[line["productId"]]["stock"] += line["quantity"]
                released += 1
        db["reservations"] = {}
    console.banner(f"{released} reserved stock line(s) returned to stock.")


def print_links(target: Target) -> None:
    c = target.camunda
    console.info(f"   [{target.name}] Tasklist: {c.tasklist}   (Processes → 'process-f1-checkout' → Start process)", "green")
    console.info(f"   [{target.name}] Operate:  {c.operate}   "
                 + ("(your Camunda login)" if c.saas else "(login demo / demo)"), "green")


# ── entry point ────────────────────────────────────────────────────────────────

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", choices=["local", "cloud", "both"], default="local",
                    help="which Camunda to use (default: local)")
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

    kinds = ["local", "cloud"] if args.target == "both" else [args.target]
    targets = [t for t in (connect(k) for k in kinds) if t]
    if not targets:
        return 1
    if len(targets) < len(kinds):
        console.info("   Continuing with the target(s) that connected.", "yellow")

    if args.cancel_all:
        for t in targets:
            cancel_processes(t)
        release_reservations()
        return 0

    if not args.no_deploy:
        deployed = []
        for t in targets:
            try:
                deploy(t)
                deployed.append(t)
            except CamundaError as exc:
                console.info(f"[{t.name}] Deployment rejected: {exc}", "red")
        targets = deployed
        if not targets:
            return 1

    stops = [runtime.start(t.camunda) for t in targets]
    console.banner(f"Workers running for {len(JOBS)} job types on {', '.join(t.name for t in targets)}"
                   " · watching Tasklist for customer steps")
    for t in targets:
        print_links(t)
    if any(t.camunda.saas for t in targets):
        console.info(f"   Console:  {HUB_URL}", "green")
    console.info("   Press Ctrl+C to stop.\n")

    for t in targets:
        if args.start:
            pi = t.camunda.start_process("process-f1-checkout", {"sessionEmail": WHO[args.start]})
            console.line("F1", pi["processInstanceKey"], "▶", f"[{t.name}] Order started",
                         f"as {args.start} - open Tasklist → Tasks")
            console.info(f"   [{t.name}] Follow it live: {t.camunda.operate}/processes/{pi['processInstanceKey']}", "green")
        if not args.no_open:
            webbrowser.open(t.camunda.tasklist)
            webbrowser.open(t.camunda.operate)

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        for stop in stops:
            stop.set()
        console.banner("\nWorkers stopped. Orders waiting in Tasklist stay there until you run main.py again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())