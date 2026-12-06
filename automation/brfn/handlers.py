"""Job handlers: one function per job type in the BPMN models.

Each handler receives the job's variables and returns the variables to send back to Camunda.
Every handler also appends a line to `activityLog`, which the Tasklist forms show as
"What has happened so far" and Operate shows as a process variable.
"""
from __future__ import annotations

import datetime
import re
import time

from . import store
from .camunda import Camunda


class BpmnError(Exception):
    def __init__(self, code: str, message: str, variables: dict | None = None):
        super().__init__(message)
        self.code, self.message, self.variables = code, message, variables or {}


def money(x: float) -> str:
    return f"£{x:,.2f}"


def r2(x: float) -> float:
    return round(x + 1e-9, 2)


def log(v: dict, step: str, detail: str) -> list:
    """Newest entry first, so the forms show the latest step at the top."""
    entries = list(v.get("activityLog") or [])
    entries.insert(0, {"time": datetime.datetime.now().strftime("%H:%M:%S"), "step": step, "detail": detail})
    return entries[:40]


def who(v: dict) -> str:
    c = v.get("customer")
    return f"{c['firstName']} {c['lastName']}" if c else "Guest"


def clean_basket(basket) -> list:
    """Merge duplicate products, drop empty or unknown lines."""
    known = store.products()
    merged: dict[str, int] = {}
    for line in basket or []:
        pid, qty = (line or {}).get("productId"), (line or {}).get("quantity")
        if pid in known and isinstance(qty, (int, float)) and qty > 0:
            merged[pid] = merged.get(pid, 0) + int(qty)
    return [{"productId": k, "quantity": q} for k, q in merged.items()]


def basket_view(basket: list) -> tuple[list, float]:
    prods, prodrs = store.products(), store.producers()
    rows, total = [], 0.0
    for line in basket:
        p = prods[line["productId"]]
        lt = r2(p["price"] * line["quantity"])
        total += lt
        rows.append({"product": p["name"], "producer": prodrs[p["producerId"]]["name"], "quantity": line["quantity"],
                     "unitPrice": money(p["price"]), "lineTotal": money(lt), "inStock": p["stock"]})
    return rows, r2(total)


def catalogue_rows() -> list:
    prodrs = store.producers()
    rows = []
    for p in store.snapshot()["products"]:
        rows.append({"productId": p["productId"], "product": p["name"], "category": p["category"],
                     "producer": prodrs[p["producerId"]]["name"], "price": p["price"],
                     "priceLabel": f"{money(p['price'])} / {p['unit']}",
                     "stock": p["stock"], "stockLabel": str(p["stock"]) if p["stock"] > 0 else "Out of stock",
                     "organic": "Yes" if p["organic"] else "No",
                     "allergens": ", ".join(p["allergens"]) or "None",
                     "harvested": p["harvestDate"], "bestBefore": p["bestBefore"]})
    return rows


# =================================================================== F1 checkout
def load_catalogue(v: dict, job: dict) -> dict:
    out: dict = {}
    entries = v.get("activityLog") or []
    if "visitStarted" not in v:
        email = (v.get("sessionEmail") or "guest").strip().lower()
        acct = next((a for a in store.snapshot()["accounts"] if a["email"] == email), None)
        customer = None if not acct else {k: acct[k] for k in ("customerId", "firstName", "lastName", "email", "postcode")}
        out.update(customer=customer, loggedIn=customer is not None, visitStarted=True)
        v = {**v, **out}
        entries = log(v, "Visit started", f"Shopping as {who(v)}" + (" (logged in)" if customer else " (will log in at checkout)"))
    basket = clean_basket(v.get("basket"))
    before = {l["productId"]: l["quantity"] for l in clean_basket(v.get("lastBasketSnapshot"))}
    prods = store.products()
    for line in basket:
        added = line["quantity"] - before.get(line["productId"], 0)
        if added > 0:
            entries = log({"activityLog": entries}, "Added to basket", f"{added} x {prods[line['productId']]['name']}")
    rows, total = basket_view(basket)
    cat = catalogue_rows()
    options = [{"label": f"{r['product']} - {r['priceLabel']} - {r['producer']} "
                         f"({'out of stock' if r['stock'] == 0 else str(r['stock']) + ' in stock'})",
                "value": r["productId"]} for r in cat]
    entries = log({"activityLog": entries}, "Browsing catalogue", f"{len(cat)} products shown, basket has {len(basket)} line(s)")
    out.update(catalogue=cat, productOptions=options, categories=sorted({r["category"] for r in cat}),
               basket=basket, basketView=rows, basketTotal=money(total), basketCount=len(basket),
               lastBasketSnapshot=basket, activityLog=entries, nextStep=None)
    out["customerLabel"] = who({**v, **out})
    out["_say"] = f"{out['customerLabel']}: {len(cat)} products, basket {len(basket)} line(s) {money(total)}"
    return out


def check_stock(v: dict, job: dict) -> dict:
    basket = clean_basket(v.get("basket"))
    prods = store.products()
    lines = [{"productId": l["productId"], "product": prods[l["productId"]]["name"], "requested": l["quantity"],
              "available": prods[l["productId"]]["stock"], "ok": prods[l["productId"]]["stock"] >= l["quantity"]}
             for l in basket]
    status = "EMPTY" if not lines else ("PARTIAL" if any(not l["ok"] for l in lines) else "OK")
    rows, total = basket_view(basket)
    short = [l for l in lines if not l["ok"]]
    detail = {"EMPTY": "basket is empty", "OK": f"all {len(lines)} line(s) in stock",
              "PARTIAL": f"{len(short)} line(s) short: " + ", ".join(l["product"] for l in short)}[status]
    return {"basket": basket, "stockStatus": status, "stockCheck": lines, "basketView": rows, "basketTotal": money(total),
            "activityLog": log(v, "Stock checked", detail), "_say": f"{status} - {detail}"}


def show_unavailable_items(v: dict, job: dict) -> dict:
    prods = store.products()
    msgs, new_basket = [], []
    for l in clean_basket(v.get("basket")):
        stock = prods[l["productId"]]["stock"]
        name = prods[l["productId"]]["name"]
        if stock >= l["quantity"]:
            new_basket.append(l)
        elif stock > 0:
            new_basket.append({"productId": l["productId"], "quantity": stock})
            msgs.append(f"- **{name}**: you asked for {l['quantity']}, only {stock} left. Reduced to {stock}.")
        else:
            msgs.append(f"- **{name}**: you asked for {l['quantity']}, none left. Removed from your basket.")
    rows, total = basket_view(new_basket)
    return {"basket": new_basket, "basketView": rows, "basketTotal": money(total), "basketDecision": None,
            "unavailableMessage": "\n".join(msgs),
            "activityLog": log(v, "Basket adjusted", f"{len(msgs)} item(s) changed because of stock"),
            "_say": f"{len(msgs)} item(s) adjusted, basket now {money(total)}"}


def identify_producers(v: dict, job: dict) -> dict:
    prods, prodrs = store.products(), store.producers()
    ids = list(dict.fromkeys(prods[l["productId"]]["producerId"] for l in clean_basket(v.get("basket"))))
    producers = [{"producerId": i, "name": prodrs[i]["name"], "postcode": prodrs[i]["postcode"],
                  "milesFromCentre": prodrs[i]["milesFromCentre"],
                  "deliveryAvailable": prodrs[i]["deliveryAvailable"], "collectionAvailable": prodrs[i]["collectionAvailable"],
                  "offersDelivery": prodrs[i]["deliveryAvailable"],      # input of the delivery-options DMN
                  "delivery": "Yes" if prodrs[i]["deliveryAvailable"] else "No",
                  "collection": "Yes" if prodrs[i]["collectionAvailable"] else "No"} for i in ids]
    names = ", ".join(p["name"] for p in producers)
    return {"producers": producers, "producerNames": names, "deliveryChoice": None,
            "activityLog": log(v, "Producers identified", f"{len(producers)} producer(s): {names}"),
            "_say": f"{len(producers)} producer(s): {names}"}


def prepare_order_summary(v: dict, job: dict) -> dict:
    settings = store.snapshot()["settings"]
    basket = clean_basket(v.get("basket"))
    rows, subtotal = basket_view(basket)
    choice = v.get("deliveryChoice") or "collection"
    fee = settings["deliveryFee"] if choice == "delivery" else 0.0
    total = r2(subtotal + fee)
    ready = (datetime.date.today() + datetime.timedelta(hours=settings["minLeadTimeHours"])).isoformat()
    lines = "\n".join(f"| {r['quantity']} | {r['product']} | {r['producer']} | {r['lineTotal']} |" for r in rows)
    summary = (f"**Customer:** {who(v)}\n\n| Qty | Product | Producer | Line total |\n|---|---|---|---|\n{lines}\n\n"
               f"Subtotal **{money(subtotal)}** · {choice.capitalize()} fee **{money(fee)}** · Total **{money(total)}**\n\n"
               f"Producers need {settings['minLeadTimeHours']} hours' notice: earliest fulfilment **{ready}**.")
    return {"orderLines": rows, "subtotal": subtotal, "deliveryFee": fee, "orderTotal": total,
            "orderTotalLabel": money(total), "earliestFulfilment": ready, "orderSummary": summary,
            "reviewDecision": None,
            "activityLog": log(v, "Order summary prepared", f"{choice}, total {money(total)}"),
            "_say": f"{choice}, {len(rows)} line(s), total {money(total)}"}


def reserve_stock(v: dict, job: dict) -> dict:
    basket = clean_basket(v.get("basket"))
    pik = str(job["processInstanceKey"])
    with store.Tx() as db:
        prods = {p["productId"]: p for p in db["products"]}
        if v.get("simulateStockChange") and basket:
            prods[basket[0]["productId"]]["stock"] = 0          # test switch on the Review Order form
        short = [prods[l["productId"]]["name"] for l in basket if prods[l["productId"]]["stock"] < l["quantity"]]
        if not short:
            for l in basket:
                prods[l["productId"]]["stock"] -= l["quantity"]
            db["reservations"][pik] = basket
    if short:
        raise BpmnError("STOCK_UNAVAILABLE", "Stock changed: " + ", ".join(short),
                        {"simulateStockChange": False,
                         "activityLog": log(v, "Stock changed", "Sold out before reservation: " + ", ".join(short))})
    return {"stockReserved": True, "simulateStockChange": False,
            "activityLog": log(v, "Stock reserved", f"{len(basket)} line(s) held for this order"),
            "_say": f"{len(basket)} line(s) reserved"}


def create_order(v: dict, job: dict) -> dict:
    order_id = "ORD-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    c = v.get("customer") or {}
    order = {"orderId": order_id, "customerId": c.get("customerId"), "customerName": who(v), "customerEmail": c.get("email"),
             "lines": clean_basket(v.get("basket")), "deliveryChoice": v.get("deliveryChoice"),
             "subtotal": v.get("subtotal"), "deliveryFee": v.get("deliveryFee"), "total": v.get("orderTotal"),
             "earliestFulfilment": v.get("earliestFulfilment"), "status": "PENDING_PAYMENT",
             "checkoutInstance": str(job["processInstanceKey"]), "createdAt": datetime.datetime.now().isoformat(timespec="seconds")}
    with store.Tx() as db:
        db["orders"][order_id] = order
    return {"order": order, "orderId": order_id,
            "activityLog": log(v, "Order created", f"{order_id} for {v.get('orderTotalLabel')}"), "_say": order_id}


def split_by_producer(v: dict, job: dict) -> dict:
    prods, prodrs = store.products(), store.producers()
    groups: dict[str, list] = {}
    for l in v["order"]["lines"]:
        groups.setdefault(prods[l["productId"]]["producerId"], []).append(l)
    producer_orders = []
    for pid, lines in groups.items():
        items = [{"product": prods[l["productId"]]["name"], "quantity": l["quantity"],
                  "lineTotal": r2(prods[l["productId"]]["price"] * l["quantity"])} for l in lines]
        producer_orders.append({"orderId": v["orderId"], "producerId": pid, "producer": prodrs[pid]["name"],
                                "producerEmail": prodrs[pid]["email"], "items": items,
                                "total": r2(sum(i["lineTotal"] for i in items))})
    return {"producerOrders": producer_orders,
            "activityLog": log(v, "Order split", f"{len(producer_orders)} producer order(s)"),
            "_say": ", ".join(f"{p['producer']} {money(p['total'])}" for p in producer_orders)}


HANDOVER = ["order", "orderId", "producerOrders", "customer", "orderLines", "orderSummary", "orderTotal",
            "orderTotalLabel", "deliveryChoice", "earliestFulfilment", "sessionEmail"]


def publish_order_ready(v: dict, job: dict, camunda: Camunda) -> dict:
    name = (job.get("customHeaders") or {}).get("messageName", "OrderReadyForPayment")
    payload = {k: v.get(k) for k in HANDOVER}
    payload["checkoutInstance"] = str(job["processInstanceKey"])
    payload.update(declineCount=0, retryCount=0, paymentDecision=None, paymentStatus=None, paymentFailureReason=None)
    payload["activityLog"] = log(v, "Handed over to payment", f"F2 started for {v.get('orderId')}")
    camunda.publish_message(name, v.get("orderId") or "", payload)
    return {"activityLog": payload["activityLog"], "_say": f"message '{name}' published -> F2 Payment starts"}


# =================================================================== F2 payment
TEST_CARDS = {"tok_sandbox_approve": "APPROVED", "tok_sandbox_decline": "DECLINED", "tok_sandbox_unavailable": "UNAVAILABLE",
              "tok_sandbox_invalid": "DECLINED"}


def submit_payment(v: dict, job: dict) -> dict:
    card = v.get("paymentCard") or {}
    outcome = TEST_CARDS.get(card.get("token"), "DECLINED")
    if outcome == "UNAVAILABLE":
        raise BpmnError("PAYMENT_SERVICE_UNAVAILABLE", "Sandbox payment service did not respond",
                        {"activityLog": log(v, "Payment service down", "will retry automatically")})
    declines = int(v.get("declineCount") or 0)
    if outcome == "APPROVED":
        ref = "SBX-" + str(int(time.time() * 1000))[-10:]
        return {"paymentStatus": "APPROVED", "paymentReference": ref, "paymentFailureReason": None,
                "activityLog": log(v, "Payment approved", f"{v.get('orderTotalLabel')} card ****{card.get('last4')} ref {ref}"),
                "_say": f"APPROVED {v.get('orderTotalLabel')} ref {ref}"}
    declines += 1
    reason = ("Card number not recognised." if card.get("token") == "tok_sandbox_invalid"
              else "Your card was declined by the bank (sandbox).")
    return {"paymentStatus": "DECLINED", "declineCount": declines,
            "paymentFailureReason": f"{reason} Attempt {declines} of 3.",
            "activityLog": log(v, "Payment declined", f"attempt {declines} of 3"),
            "_say": f"DECLINED (attempt {declines} of 3)"}


def release_stock(v: dict, job: dict) -> dict:
    order = dict(v.get("order") or {})
    key = order.get("checkoutInstance") or v.get("checkoutInstance")
    with store.Tx() as db:
        held = db["reservations"].pop(str(key), [])
        prods = {p["productId"]: p for p in db["products"]}
        for l in held:
            prods[l["productId"]]["stock"] += l["quantity"]
        reason = ("Cancelled by the customer" if v.get("paymentDecision") == "cancel"
                  else "Too many declined payments" if int(v.get("declineCount") or 0) >= 3
                  else "Payment not completed in time")
        order.update(status="PAYMENT_FAILED", failureReason=reason)
        if order.get("orderId"):
            db["orders"][order["orderId"]] = order
    return {"order": order, "activityLog": log(v, "Stock released", f"{len(held)} line(s) back on sale - {reason}"),
            "_say": f"{len(held)} line(s) returned to stock ({reason})"}


def update_inventory(v: dict, job: dict) -> dict:
    order = v.get("order") or {}
    key = str(order.get("checkoutInstance") or v.get("checkoutInstance"))
    with store.Tx() as db:
        sold = db["reservations"].pop(key, [])
        threshold = db["settings"]["lowStockThreshold"]
        low = [p["name"] for p in db["products"] if p["stock"] <= threshold]
    return {"inventoryUpdate": {"sold": sold, "lowStock": low},
            "_say": f"sold {len(sold)} line(s); low stock: {', '.join(low) or 'none'}"}


def confirm_order(v: dict, job: dict) -> dict:
    order = dict(v.get("order") or {})
    order.update(status="CONFIRMED", paymentReference=v.get("paymentReference"),
                 paidAt=datetime.datetime.now().isoformat(timespec="seconds"))
    note = {"to": order.get("customerEmail"), "subject": f"Your BRFN order {order.get('orderId')} is confirmed",
            "body": f"Thank you {order.get('customerName')}. Total paid {v.get('orderTotalLabel')}. "
                    f"Earliest fulfilment {order.get('earliestFulfilment')}."}
    with store.Tx() as db:
        db["orders"][order["orderId"]] = order
        db["outbox"].append({"type": "customer", **note})
    producers = ", ".join(p["producer"] for p in v.get("producerOrders") or [])
    entries = log(v, "Order confirmed", f"confirmation email queued to {note['to']}")
    entries = log({"activityLog": entries}, "Producers notified", producers or "-")
    settlements = [{"producer": s["producer"], "orderValue": money(s["total"]), "commission": money(s["commission"]),
                    "producerReceives": money(s["producerAmount"])} for s in v.get("producerSettlements") or []]
    return {"order": order, "customerNotification": note, "activityLog": entries, "settlementView": settlements,
            "_say": f"email -> {note['to']}"}


def notify_producers(v: dict, job: dict) -> dict:
    s = v.get("settlement") or {}
    po = next((p for p in v.get("producerOrders") or [] if p["producer"] == s.get("producer")), {})
    note = {"to": po.get("producerEmail"), "subject": f"New BRFN order {v.get('orderId')}",
            "items": [f"{i['quantity']} x {i['product']}" for i in po.get("items", [])],
            "youReceive": money(s.get("producerAmount") or 0), "fulfilBy": v.get("earliestFulfilment")}
    with store.Tx() as db:
        db["outbox"].append({"type": "producer", **note})
    return {"_say": f"{s.get('producer')}: {', '.join(note['items'])} ({note['youReceive']})"}


def record_commission(v: dict, job: dict) -> dict:
    rows = v.get("producerSettlements") or []
    week = datetime.date.today().isocalendar()
    entries = [{"orderId": v.get("orderId"), "producer": s["producer"], "gross": s["total"],
                "commission": r2(s["commission"]), "producerAmount": r2(s["producerAmount"]),
                "settlementWeek": f"{week[0]}-W{week[1]:02d}", "status": "PENDING_WEEKLY_SETTLEMENT"} for s in rows]
    total = r2(sum(e["commission"] for e in entries))
    with store.Tx() as db:
        db["ledger"].extend(entries)
    return {"commissionRecorded": entries, "commissionTotal": total, "commissionTotalLabel": money(total),
            "_say": f"{money(total)} commission over {len(entries)} producer(s)"}


# =================================================================== Authentication
def check_credentials(v: dict, job: dict) -> dict:
    email = (v.get("email") or "").strip().lower()
    attempts = int(v.get("loginAttempts") or 0) + 1
    acct = next((a for a in store.snapshot()["accounts"]
                 if a["email"] == email and a["passwordHash"] == store.hash_password(v.get("password") or "")), None)
    out = {"password": None, "loginAttempts": attempts}          # never keep the password in Camunda
    if acct:
        customer = {k: acct[k] for k in ("customerId", "firstName", "lastName", "email", "postcode")}
        out.update(loggedIn=True, credentialsValid=True, customer=customer, authMessage=None,
                   activityLog=log(v, "Logged in", f"{customer['firstName']} {customer['lastName']}"),
                   _say=f"OK {email}")
    else:
        left = store.snapshot()["settings"]["maxLoginAttempts"] - attempts
        out.update(loggedIn=False, credentialsValid=False,
                   authMessage=f"Email or password not recognised. {max(left, 0)} attempt(s) left.",
                   activityLog=log(v, "Login failed", f"attempt {attempts}"), _say=f"FAILED {email} (attempt {attempts})")
    return out


def create_account(v: dict, job: dict) -> dict:
    email = (v.get("email") or "").strip().lower()
    pw = v.get("password") or ""
    problem = None
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        problem = "Please enter a valid email address."
    elif len(pw) < 8:
        problem = "Password must be at least 8 characters."
    elif not (v.get("fname") and v.get("lname")):
        problem = "Please enter your first and last name."
    out = {"password": None}
    with store.Tx() as db:
        if not problem and any(a["email"] == email for a in db["accounts"]):
            problem = "An account with this email already exists. Log in instead."
        if not problem:
            acct = {"customerId": f"C{len(db['accounts']) + 1:03d}", "firstName": v["fname"].strip(),
                    "lastName": v["lname"].strip(), "email": email, "postcode": v.get("postcode"),
                    "passwordHash": store.hash_password(pw)}
            db["accounts"].append(acct)
    if problem:
        out.update(loggedIn=False, accountCreated=False, signUpMessage=problem, activityLog=log(v, "Sign-up rejected", problem), _say=problem)
    else:
        customer = {k: acct[k] for k in ("customerId", "firstName", "lastName", "email", "postcode")}
        out.update(loggedIn=True, accountCreated=True, customer=customer, signUpMessage=None,
                   activityLog=log(v, "Account created", f"{customer['customerId']} {email}"), _say=f"created {customer['customerId']}")
    return out


# job type -> (flow label, task name, handler, needs camunda client)
JOBS = {
    "job-load-catalogue": ("F1", "Load Catalogue and Basket", load_catalogue, False),
    "job-check-stock": ("F1", "Check Stock", check_stock, False),
    "job-show-unavailable-items": ("F1", "Show Unavailable Items", show_unavailable_items, False),
    "job-identify-producers": ("F1", "Identify Producers", identify_producers, False),
    "job-prepare-order-summary": ("F1", "Prepare Order Summary", prepare_order_summary, False),
    "job-reserve-stock": ("F1", "Reserve Stock", reserve_stock, False),
    "job-create-order": ("F1", "Create Order", create_order, False),
    "job-split-by-producer": ("F1", "Split by Producer", split_by_producer, False),
    "job-publish-order-ready": ("F1", "Order ready for payment", publish_order_ready, True),
    "job-submit-payment": ("F2", "Submit Payment", submit_payment, False),
    "job-release-stock": ("F2", "Release Stock", release_stock, False),
    "job-update-inventory": ("F2", "Update Inventory", update_inventory, False),
    "job-confirm-order": ("F2", "Confirm Order to Customer", confirm_order, False),
    "job-notify-producers": ("F2", "Notify Producers", notify_producers, False),
    "job-record-commission": ("F2", "Record Commission", record_commission, False),
    "job-check-credentials": ("AUTH", "Check Credentials", check_credentials, False),
    "job-create-account": ("AUTH", "Create Account", create_account, False),
}
