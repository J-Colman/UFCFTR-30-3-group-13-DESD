"""Job workers and the Tasklist watcher.

* One thread per job type long-polls Camunda, runs the handler and completes the job.
* The watcher polls user tasks so the VS Code terminal shows what the customer is doing in Tasklist
  (task waiting -> task completed, with the choices the customer made).
"""
from __future__ import annotations

import os
import threading
import time
import traceback

from . import console
from .camunda import Camunda, CamundaError
from .handlers import JOBS, BpmnError

FLOW_OF = {"process-f1-checkout": "F1", "process-f2-payment": "F2", "process-auth-customer": "AUTH"}

# What to show in the terminal when the customer completes each user task.
TASK_CHOICES = {
    "start-visit-site": ["sessionEmail"],
    "browse-products": ["categoryFilter", "searchText"],
    "add-to-basket": ["items", "nextStep"],
    "order-confirmation": ["rating"],
    "proceed-to-checkout": ["basketTotal"],
    "amend-basket": ["basketDecision"],
    "choose-delivery-option": ["deliveryChoice"],
    "review-order": ["reviewDecision", "simulateStockChange"],
    "enter-payment-details": ["cardholderName", "paymentCard"],
    "retry-or-cancel": ["paymentDecision"],
    "login-or-signup": ["accountChoice"],
    "login": ["email"],
    "signup": ["email"],
}
HIDDEN = {"password", "cardNumber", "cardCvvCode"}


def _worker(camunda: Camunda, job_type: str, stop: threading.Event) -> None:
    flow, name, fn, needs_client = JOBS[job_type]
    while not stop.is_set():
        try:
            jobs = camunda.activate(job_type, "brfn-main-py")
        except Exception as exc:  # connection lost etc.
            console.line(flow, "-", "!", name, f"cannot reach Camunda: {exc}", "red")
            stop.wait(5)
            continue
        for job in jobs:
            key, pik = job["jobKey"], job["processInstanceKey"]
            v = job.get("variables") or {}
            try:
                result = fn(v, job, camunda) if needs_client else fn(v, job)
                say = result.pop("_say", "")
                camunda.complete(key, result)
                console.line(flow, pik, "⚙", name, say, "cyan")
            except BpmnError as err:
                camunda.throw_error(key, err.code, err.message, err.variables)
                console.line(flow, pik, "⚠", name, f"BPMN error {err.code}: {err.message}", "yellow")
            except Exception as exc:
                retries = max(int(job.get("retries", 1)) - 1, 0)
                camunda.fail(key, retries, f"{exc}\n{traceback.format_exc()}")
                console.line(flow, pik, "✖", name, f"FAILED ({retries} retries left): {exc}", "red")


def _fmt(name: str, value) -> str:
    if name in HIDDEN:
        return f"{name}=***"
    if name == "items" and isinstance(value, list):
        return "added " + ", ".join(f"{i.get('quantity')} x {i.get('productId')}" for i in value if i)
    if name == "paymentCard" and isinstance(value, dict):
        return f"card ****{value.get('last4')} ({value.get('token')})"
    return f"{name}={value}"


def _watcher(camunda: Camunda, stop: threading.Event) -> None:
    # Every new task is assigned to this Tasklist user, so the customer never has to click "Assign to me".
    # Set TASKLIST_USER= (empty) in .env to switch this off.
    assignee = os.environ.get("TASKLIST_USER", "demo")
    seen: dict[str, str] = {}
    first = True
    while not stop.is_set():
        try:
            tasks = camunda.search("user-tasks", {}, limit=200, sort=[{"field": "creationDate", "order": "DESC"}])
        except Exception:
            stop.wait(3)
            continue
        for t in reversed(tasks):
            key, state = str(t["userTaskKey"]), t.get("state")
            if seen.get(key) == state:
                continue
            seen[key] = state
            if first:                        # don't replay history at start-up, just tidy up assignments
                if state == "CREATED" and assignee and not t.get("assignee"):
                    try:
                        camunda.assign(key, assignee)
                    except CamundaError:
                        pass
                continue
            flow = FLOW_OF.get(t.get("processDefinitionId"), "?")
            pik = t.get("processInstanceKey")
            if state == "CREATED":
                note = "waiting for the customer in Tasklist"
                if assignee and not t.get("assignee"):
                    try:
                        camunda.assign(key, assignee)
                        note += f" (assigned to {assignee})"
                    except CamundaError as exc:
                        if "404" not in str(exc):        # 404 = task already completed, nothing to do
                            note += f" (could not assign to {assignee}: check TASKLIST_USER in .env)"
                console.line(flow, pik, "⏳", t.get("name", ""), note, "yellow")
            elif state == "COMPLETED":
                detail = ""
                wanted = TASK_CHOICES.get(t.get("elementId"), [])
                if wanted:
                    try:
                        vars_ = camunda.instance_variables(pik)
                        vars_.update(camunda.scope_variables(t["elementInstanceKey"]))
                        detail = "  ".join(_fmt(n, vars_.get(n)) for n in wanted if n in vars_)
                    except CamundaError:
                        pass
                console.line(flow, pik, "✔", t.get("name", ""), f"customer completed {detail}", "green")
            elif state == "CANCELED":
                console.line(flow, pik, "⌛", t.get("name", ""), "task closed (timer, cancel or error)", "grey")
        first = False
        stop.wait(1)


def start(camunda: Camunda) -> threading.Event:
    stop = threading.Event()
    for job_type in JOBS:
        threading.Thread(target=_worker, args=(camunda, job_type, stop), daemon=True, name=job_type).start()
    threading.Thread(target=_watcher, args=(camunda, stop), daemon=True, name="tasklist-watcher").start()
    return stop
