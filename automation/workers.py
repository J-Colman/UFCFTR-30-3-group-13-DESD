"""
Camunda 8 job workers for the Bristol Regional Food Network marketplace (Group 13, Case 2).

One handler per job type in the three deployed processes:
  * process-auth-customer  (models/camunda/bpmn/sub-processes/bpmn-authenticate-customer.bpmn)
  * process-f1-checkout    (models/camunda/bpmn/operational-bpmn-f1-checkout.bpmn)
  * process-f2-payment     (models/camunda/bpmn/operational-bpmn-f2-payment.bpmn)

Each handler reads process variables, does the business logic against the SQLite
sandbox store (store.py), and returns the variables the next gateway or task needs.
Business errors are raised as JobError with the exact errorCode caught in the BPMN.

Money is always in pence (integers). Card numbers, CVVs and passwords are overwritten
with null as soon as they are no longer needed, and only masked card numbers are kept.
Customer and producer notices are SIMULATED: they are recorded as queued, never sent,
and the code never claims that anyone received them.
"""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from camunda_orchestration_sdk import (
    CamundaAsyncClient,
    ConnectedJobContext,
    JobError,
    MessagePublicationRequest,
    MessagePublicationRequestVariables,
    WorkerConfig,
)

import store

CARD_FIELDS = ("cardNumber", "cardCvvCode", "cardExpiryDate")
PRODUCER_LEAD_TIME = timedelta(hours=48)  # case study: producers need at least 48 hours
OPERATOR_EMAIL = "operations@brfn.example"  # Marketplace Operator in the i* models (simulated)


# Helpers

def get_vars(job: ConnectedJobContext) -> dict:
    return job.variables.to_dict()


def pence(value) -> int:
    """Round any number (e.g. 22.5 from the FEEL 5% script) to whole pence, half up."""
    return int(Decimal(str(value or 0)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def gbp(value_in_pence) -> str:
    return f"£{pence(value_in_pence) / 100:,.2f}"


def audit(job: ConnectedJobContext, event: str, detail: str = "",
          order_id: str | None = None, revision: int | None = None) -> None:
    """Append-only audit trail in SQLite (backlog R15). No card numbers or passwords go in here."""
    store.add_audit(str(job.process_instance_key), job.element_id, event, detail, order_id, revision)
    rev = f" (order r{revision})" if revision else ""
    job.log.info(f"[audit] {event} {detail}{rev}")


def queue_notice(job: ConnectedJobContext, order_id, recipient: str, kind: str, body: str) -> None:
    """SIMULATED notice: recorded as queued in the database, never actually sent."""
    store.queue_notification(order_id, recipient, kind, body)
    job.log.info(f"Simulated email queued (not sent) to {recipient}: {body}")


def custom_header(job: ConnectedJobContext, key: str, default: str) -> str:
    headers = getattr(job, "custom_headers", None)
    try:
        as_dict = headers.to_dict() if hasattr(headers, "to_dict") else dict(headers or {})
    except (TypeError, ValueError):
        return default
    return as_dict.get(key) or default


def luhn_ok(number: str) -> bool:
    total = 0
    for i, digit in enumerate(int(c) for c in reversed(number)):
        if i % 2:
            digit = digit * 2 - 9 if digit > 4 else digit * 2
        total += digit
    return total % 10 == 0


def expiry_ok(expiry: str) -> bool:
    """Accepts MM/YY and rejects cards that have expired."""
    try:
        month, year = str(expiry).strip().split("/")
        month, year = int(month), 2000 + int(year)
    except (ValueError, AttributeError):
        return False
    today = datetime.now(timezone.utc)
    return 1 <= month <= 12 and (year, month) >= (today.year, today.month)


def mask(card: str) -> str:
    return f"**** **** **** {card[-4:]}" if len(card) >= 4 else "****"


# Authenticate Customer sub-process (process-auth-customer)
# Forms: form-login-or-signup (accountChoice), form-login (email, password),
#        form-signup (fname, lname, email, password)
# Gateways: Valid? (=credentialsValid = true), Too many attempts? (=loginAttempts >= 3)

def _logged_in(account: dict, attempts: int) -> dict:
    return {
        "credentialsValid": True,
        "loggedIn": True,
        "loginAttempts": attempts,
        "customerId": account["customerId"],
        "customerName": account["name"],
        "customerEmail": account["email"],
        "password": None,  # the call activity copies variables up to F1, so never keep it
        "authMessage": None,
    }


async def check_credentials(job: ConnectedJobContext) -> dict[str, object]:
    v = get_vars(job)
    email = str(v.get("email") or "").strip().lower()
    attempts = int(v.get("loginAttempts") or 0)
    account = store.get_account(email)

    if account and store.password_matches(account, v.get("password") or ""):
        audit(job, "LOGIN_SUCCEEDED", account["customerId"])
        return _logged_in(account, attempts)

    # Failed: count it and let the model's "Too many attempts?" gateway decide.
    attempts += 1
    audit(job, "LOGIN_FAILED", f"attempt {attempts}")
    return {
        "credentialsValid": False,
        "loggedIn": False,
        "loginAttempts": attempts,
        "password": None,
        "authMessage": f"Email or password not recognised (attempt {attempts} of 3).",
    }


async def create_account(job: ConnectedJobContext) -> dict[str, object]:
    v = get_vars(job)
    email = str(v.get("email") or "").strip().lower()
    name = f'{str(v.get("fname") or "").strip()} {str(v.get("lname") or "").strip()}'.strip()

    existing = store.get_account(email)
    if existing:
        # The model goes straight from Create Account to "Authenticated", so a duplicate can only continue if it is really the same person; otherwise stop the checkout.
        if store.password_matches(existing, v.get("password") or ""):
            audit(job, "LOGIN_SUCCEEDED", f'{existing["customerId"]} (signed up again)')
            return _logged_in(existing, 0)
        audit(job, "SIGNUP_REJECTED", "email already registered")
        raise JobError(error_code="AUTH_FAILED",
                       message="An account with this email already exists.")

    account = store.add_account(email, v.get("password") or "", name)
    audit(job, "ACCOUNT_CREATED", account["customerId"])
    return _logged_in(account, 0)



# F1: Multi-vendor order assembly, stock validation and checkout (process-f1-checkout)

def _basket_from(v: dict) -> list[dict]:
    """The basket variable, cleaned: repeated products merged, empty lines dropped."""
    merged: dict[str, int] = {}
    for line in v.get("basket") or []:
        quantity = int(line.get("quantity") or 0)
        if line.get("productId") and quantity > 0:
            merged[line["productId"]] = merged.get(line["productId"], 0) + quantity
    return [{"productId": pid, "quantity": q} for pid, q in merged.items()]


def _short_date(iso: str | None) -> str:
    return datetime.strptime(iso, "%Y-%m-%d").strftime("%d %b %Y") if iso else "-"


async def load_catalogue(job: ConnectedJobContext) -> dict[str, object]:
    """Runs before Browse Products every time the customer (re)enters the shop, so the page
    always shows live data from the database.

    catalogueItems -> one row per product for the Browse Products dynamic list:
                      display (markdown shown in the row), available (the quantity limit,
                      0 if sold out, out of season or past best-before), quantity (how many to
                      ADD to the basket, always 0 on arrival) and productCategory (used by the
                      form's search and category filter).
    basketItems    -> one row per basket line for the "In your basket" dynamic list: display,
                      unitPrice (pence), available, quantity (editable) and remove (a checkbox).
                      basketPrices repeats the unit prices for the live total under the list. basketOrder holds
                      each row's product id, for the same reason as catalogueOrder below.
    basketTotal    -> the goods total line shown under the basket list.
    categoryOptions -> the Category dropdown's options, built from the categories on sale
                      (in catalogue order), with "All categories" first.
    productIndex   -> a read-only copy of each row's display and productCategory. Inside the
                      form the dynamic list replaces catalogueItems with {quantity} rows, so the
                      "no products match" message needs its own copy to test the filters on.
    catalogueOrder -> the product id of each row, in the same order. Camunda only submits the
                      input fields of a dynamic list (each row comes back as {quantity}), so
                      Update Basket Summary uses this to know which product each row was.
    """
    basket = _basket_from(get_vars(job))
    items, order, on_sale = [], [], 0
    last_category = None
    for p in store.list_products():
        producer = store.get_producer(p["producerId"])
        reason = store.not_sellable_reason(p)
        available = 0 if reason else p["stock"]
        if reason:
            status = f"Unavailable: {reason}"
        elif available == 0:
            status = "Sold out"
        else:
            status = None
            on_sale += 1
        delivery = "delivery or collection" if producer["offersDelivery"] else "collection only"
        miles = producer.get("milesFromCentre")
        display = (
            f'**{p["name"]}** · {gbp(p["unitPrice"])} · {p["category"]}{" · Organic" if p["organic"] else ""}  \n'
            f'{producer["name"]}, {producer.get("town") or ""}'
            f'{f" ({miles:g} miles)" if miles is not None else ""} · {delivery}  \n'
            f'Allergens: {", ".join(p["allergens"]) or "none"} · Harvested or made {_short_date(p["harvestDate"])} · '
            f'Best before {_short_date(p["bestBefore"])}  \n'
            f'{p.get("storage") or ""}{f" · **{status}**" if status else ""}'
        )
        items.append({"productId": p["productId"], "display": display, "available": available,
                      "quantity": 0,
                      "productCategory": p["category"],
                      "heading": p["category"] if p["category"] != last_category else None})  # new
        last_category = p["category"] 
        order.append(p["productId"])
    audit(job, "CATALOGUE_LOADED", f"{on_sale} of {len(items)} product(s) on sale")
    return {"catalogueItems": items, "catalogueOrder": order,
            "categoryOptions": [{"label": "All categories", "value": "all"}] + [
                {"label": c, "value": c} for c in dict.fromkeys(r["productCategory"] for r in items)],
            "categoryFilter": "all",
            "productIndex": [{"display": r["display"], "productCategory": r["productCategory"]}
                             for r in items],
            "basketSummary": basket_summary(basket) if basket else None,
            **basket_rows(basket)}


def basket_rows(basket: list[dict]) -> dict[str, object]:
    """The basket as rows for the 'In your basket' dynamic list on Browse Products."""
    rows, order = [], []
    for line in basket:
        product = store.get_product(line["productId"])
        if product is None:
            continue
        producer = store.get_producer(product["producerId"])
        reason = store.not_sellable_reason(product)
        available = 0 if reason else product["stock"]
        note = f" · **Unavailable: {reason}**" if reason else (" · **Sold out**" if available == 0 else "")
        rows.append({
            "productId": product["productId"],
            "display": f'**{product["name"]}** · {gbp(product["unitPrice"])} each · {producer["name"]}{note}',
            "unitPrice": product["unitPrice"],
            "available": available, "quantity": min(line["quantity"], available), "remove": False})
        order.append(product["productId"])
    goods = sum(g["subtotal"] for g in group_by_producer(basket))
    total = f"Goods total: {gbp(goods)}, before any delivery fees" if rows else "Your basket is empty."
    # Inside the form the list replaces basketItems with {quantity, remove} rows, so the live total under the list reads the prices from this separate copy (same order).
    return {"basketItems": rows, "basketOrder": order, "basketTotal": total,
            "basketPrices": [r["unitPrice"] for r in rows]}


def group_by_producer(basket: list[dict]) -> list[dict]:
    """The basket split into one group per producer, with item details and a subtotal.
    Used for the basket summary and as the 'producers' input of the delivery DMN."""
    groups: dict[str, dict] = {}
    for line in basket:
        product = store.get_product(line["productId"])
        if product is None: 
            continue
        producer = store.get_producer(product["producerId"])
        group = groups.setdefault(producer["producerId"], {
            "producerId": producer["producerId"], "name": producer["name"], "email": producer["email"],
            "offersDelivery": producer["offersDelivery"], "items": [], "subtotal": 0})
        line_total = product["unitPrice"] * int(line["quantity"])
        group["items"].append({
            "productId": product["productId"], "name": product["name"], "quantity": int(line["quantity"]),
            "unitPrice": product["unitPrice"], "lineTotal": line_total, "allergens": product["allergens"],
            "organic": product["organic"], "bestBefore": product["bestBefore"]})
        group["subtotal"] += line_total
    return list(groups.values())


def basket_summary(basket: list[dict]) -> str:
    """Readable basket for the forms ({{basketSummary}}), grouped by producer. Used until
    Prepare Order Summary builds the final orderSummary with the delivery choice applied."""
    groups = group_by_producer(basket)
    if not groups:
        return "Your basket is empty."
    lines = []
    for g in groups:
        items = ", ".join(f'{i["name"]} x{i["quantity"]} at {gbp(i["unitPrice"])} each' for i in g["items"])
        how = f"delivery (+{gbp(store.DELIVERY_FEE)}) or collection" if g["offersDelivery"] else "collection only"
        lines.append(f'- **{g["name"]}**: {items} = {gbp(g["subtotal"])} ({how})')
    goods = sum(g["subtotal"] for g in groups)
    return "\n".join(lines) + f"\n\nGoods total: {gbp(goods)}, before any delivery fees"


def _catalogue_rows(rows: list, order: list, v: dict) -> list[tuple]:
    """Pairs each submitted catalogue row with its productId.

    With no filter every row is submitted, one per product, in catalogue order. With a
    category or search filter the form clears the hidden rows on submit and the visible
    ones lose their positions, so the visible products are worked out here with the same
    rules as the form and matched, in order, to the rows that came back."""
    search = (v.get("searchText") or "").lower()
    category = v.get("categoryFilter")
    if not search and category in (None, "all"):
        if len(rows) != len(order):
            raise ValueError("catalogueItems and catalogueOrder have different lengths")
        return list(zip(order, rows))
    index = v.get("productIndex") or []
    if len(index) != len(order):
        raise ValueError("productIndex and catalogueOrder have different lengths")
    visible = [pid for pid, p in zip(order, index)
               if (not search or search in (p.get("display") or "").lower())
               and (category in (None, "all") or p.get("productCategory") == category)]
    submitted = [row for row in rows if row is not None]
    if len(submitted) != len(visible):
        raise ValueError(f"{len(submitted)} catalogue rows submitted but {len(visible)} products were visible")
    return list(zip(visible, submitted))


async def update_basket_summary(job: ConnectedJobContext) -> dict[str, object]:
    """Runs after Browse Products: the edited basket rows (minus removed ones) plus whatever
    was added from the catalogue become the new basket, and basketSummary is refreshed so
    every later form can show it."""
    v = get_vars(job)
    lines = []
    basket_rows_in, basket_order = v.get("basketItems"), v.get("basketOrder")
    if basket_rows_in is not None and basket_order is not None:
        if len(basket_rows_in) != len(basket_order):
            raise ValueError("basketItems and basketOrder have different lengths")
        lines += [{"productId": pid, "quantity": int((row or {}).get("quantity") or 0)}
                  for pid, row in zip(basket_order, basket_rows_in) if not (row or {}).get("remove")]
    else:  # no basket list submitted so keep the basket as it was
        lines += v.get("basket") or []
    rows, order = v.get("catalogueItems"), v.get("catalogueOrder")
    if rows is not None and order:
        lines += [{"productId": pid, "quantity": int((row or {}).get("quantity") or 0)}
                  for pid, row in _catalogue_rows(rows, order, v)]
    basket = _basket_from({"basket": lines})
    audit(job, "BASKET_UPDATED", f"{len(basket)} line(s)")
    return {"basket": basket, "basketSummary": basket_summary(basket)}


async def check_stock(job: ConnectedJobContext) -> dict[str, object]:
    """Gateway 'Stock Available?': =stockStatus = "EMPTY" / ="PARTIAL" / default (all available).
    A product counts as unavailable if it is short, out of season or past its best-before date."""
    v = get_vars(job)
    basket = _basket_from(v)
    # After 'Continue' on Amend Basket, use the cut-down basket. This stops the PARTIAL loop.
    if v.get("basketDecision") == "continue" and v.get("updatedBasket") is not None:
        basket = v["updatedBasket"] 

    unavailable = []
    for line in basket:
        product = store.get_product(line["productId"])
        if product is None:
            available, reason = 0, "no longer listed"
        elif (reason := store.not_sellable_reason(product)) is not None:
            available = 0
        else:
            available, reason = product["stock"], None
        if available < line["quantity"]:
            unavailable.append({
                "productId": line["productId"],
                "name": product["name"] if product else line["productId"],
                "requested": line["quantity"],
                "available": available,
                "reason": reason or "not enough stock",
            })

    status = "EMPTY" if not basket else "PARTIAL" if unavailable else "ALL_AVAILABLE"
    audit(job, "STOCK_CHECKED", f"{status}, {len(basket)} line(s)")
    return {
        "basket": basket,
        "stockStatus": status,
        "unavailableItems": unavailable,
        "updatedBasket": None,
        "basketDecision": None,  
        "unavailableMessage": None,  # show_unavailable_items sets it again if needed
        "basketSummary": basket_summary(basket),
    }


async def show_unavailable_items(job: ConnectedJobContext) -> dict[str, object]:
    """Prepares the message shown on Amend Basket ({{unavailableMessage}}) and the
    cut-down basket used if the customer chooses 'continue'."""
    v = get_vars(job)
    short = {u["productId"]: u for u in v.get("unavailableItems") or []}
    updated = []
    for line in v.get("basket") or []:
        quantity = short[line["productId"]]["available"] if line["productId"] in short else line["quantity"]
        if quantity > 0:
            updated.append({"productId": line["productId"], "quantity": quantity})
    message = "; ".join(
        f'{u["name"]}: you asked for {u["requested"]}, {u["available"]} available ({u.get("reason", "not enough stock")})'
        for u in short.values()
    )
    return {"updatedBasket": updated, "unavailableMessage": message}


async def identify_producers(job: ConnectedJobContext) -> dict[str, object]:
    """'producers' is the input collection of the Determine Delivery Options DMN."""
    basket = get_vars(job).get("basket") or []
    producers = group_by_producer(basket)
    audit(job, "PRODUCERS_IDENTIFIED", ", ".join(p["name"] for p in producers))
    return {"producers": producers, "basketSummary": basket_summary(basket)}


async def prepare_order_summary(job: ConnectedJobContext) -> dict[str, object]:
    """Applies the customer's delivery choice per producer. deliveryOptions[i] is the DMN
    result for producers[i]; a producer that does not deliver stays on collection."""
    v = get_vars(job)
    choice = v.get("deliveryChoice") or "collection"
    options = v.get("deliveryOptions") or []

    producers, lines, total = [], [], 0
    for i, producer in enumerate(v.get("producers") or []):
        offered = options[i] if i < len(options) and options[i] else ["collection"]
        if isinstance(offered, str):
            offered = [offered]
        method = choice if choice in offered else "collection"
        fee = store.DELIVERY_FEE if method == "delivery" else 0
        producer_total = producer["subtotal"] + fee
        producers.append({**producer, "deliveryMethod": method, "deliveryFee": fee, "total": producer_total})
        total += producer_total

        items = ", ".join(f'{item["name"]} x{item["quantity"]}' for item in producer["items"])
        allergens = sorted({a for item in producer["items"] for a in item.get("allergens") or []})
        allergen_text = f' (contains: {", ".join(allergens)})' if allergens else ""
        fee_text = f" + {gbp(fee)} delivery" if fee else ""
        lines.append(f'- **{producer["name"]}** ({method}): {items}{allergen_text} = '
                     f'{gbp(producer["subtotal"])}{fee_text}')

    summary = "\n".join(lines) + f"\n\n**Total to pay: {gbp(total)}**"
    address = _delivery_address(v)
    if address and any(p["deliveryMethod"] == "delivery" for p in producers):
        summary += f"\n\n**Deliver to:** {address}"
    return {"producers": producers, "totalAmount": total, "orderSummary": summary}


def _delivery_address(v: dict) -> str | None:
    """The address typed on Choose Delivery Option, on one line. The form hides (and so does
    not submit) the field for collection, but an address from an earlier pass can still be in
    the process, so callers only use it when something is actually being delivered."""
    lines = [line.strip() for line in str(v.get("deliveryAddress") or "").splitlines()]
    return ", ".join(line for line in lines if line) or None


async def reserve_stock(job: ConnectedJobContext) -> dict[str, object]:
    """All-or-nothing reservation. STOCK_UNAVAILABLE -> boundary 'Stock changed, re-check'."""
    reservation_id = f"RES-{job.process_instance_key}"  # same id if the job is retried
    basket = get_vars(job).get("basket") or []
    try:
        newly_reserved = store.reserve(reservation_id, basket)
    except store.StockShortError as err:
        audit(job, "STOCK_UNAVAILABLE", ", ".join(err.short))
        raise JobError(error_code="STOCK_UNAVAILABLE",
                       message=f"Stock changed for {', '.join(err.short)}") from err
    if newly_reserved:
        audit(job, "STOCK_RESERVED", reservation_id)
    return {"reservationId": reservation_id}


async def create_order(job: ConnectedJobContext) -> dict[str, object]:
    v = get_vars(job)
    order_id = f"ORD-{job.process_instance_key}"  # a retry returns the same order
    revision = store.create_order(
        order_id,
        status="PENDING_PAYMENT",
        customerId=v.get("customerId"),
        reservationId=v.get("reservationId"),
        deliveryChoice=v.get("deliveryChoice"),
        totalAmount=v.get("totalAmount"),
        basket=v.get("basket"),
    )
    audit(job, "ORDER_CREATED", f'{order_id} {gbp(v.get("totalAmount"))}', order_id, revision)
    address = _delivery_address(v)
    if v.get("deliveryChoice") == "delivery" and address:
        audit(job, "DELIVERY_ADDRESS", address, order_id, revision)
    return {"orderId": order_id, "orderStatus": "PENDING_PAYMENT", "orderRevision": revision}


async def split_by_producer(job: ConnectedJobContext) -> dict[str, object]:
    """Builds producerOrders. F2's script task reads producerOrder.producer and producerOrder.total."""
    v = get_vars(job)
    order_id = v["orderId"]
    producer_orders = [{
        "subOrderId": f"{order_id}-{n:02d}",
        "producer": {"producerId": p["producerId"], "name": p["name"], "email": p["email"]},
        "total": p.get("total", p["subtotal"]),  # pence, includes that producer's delivery fee
        "deliveryMethod": p.get("deliveryMethod", "collection"),
        "items": p["items"],
    } for n, p in enumerate(v.get("producers") or [], start=1)]

    revision = store.update_order(order_id, producerOrders=producer_orders)
    audit(job, "ORDER_SPLIT", f"{order_id} into {len(producer_orders)} producer order(s)", order_id, revision)
    return {"producerOrders": producer_orders, "orderRevision": revision}


async def publish_order_ready(job: ConnectedJobContext) -> dict[str, object]:
    """Message end event 'Order ready for payment'. Starts F2 via its message start event."""
    v = get_vars(job)
    order_id = v.get("orderId")
    if not order_id:
        # Fail the job (shows as an incident in Operate) rather than inventing an order.
        raise ValueError("orderId is missing, so the order cannot be handed to payment")

    message_name = custom_header(job, "messageName", "OrderReadyForPayment")
    payload = {
        "orderId": order_id,
        "customerId": v.get("customerId"),
        "customerName": v.get("customerName"),
        "customerEmail": v.get("customerEmail"),
        "producerOrders": v.get("producerOrders") or [],
        "reservationId": v.get("reservationId"),
        "deliveryChoice": v.get("deliveryChoice"),
        "totalAmount": v.get("totalAmount") or 0,
        "orderSummary": v.get("orderSummary"),
        "orderRevision": v.get("orderRevision"),
        "declineCount": 0,  # F2 gateways compare numbers, never null
        "retryCount": 0,
    }
    await job.client.publish_message(
        data=MessagePublicationRequest(
            name=message_name,
            correlation_key=order_id,
            message_id=f"{message_name}:{order_id}",  # a retried job cannot start F2 twice
            time_to_live=60_000,
            variables=MessagePublicationRequestVariables.from_dict(payload),
        )
    )
    audit(job, "ORDER_READY_PUBLISHED", order_id, order_id, v.get("orderRevision"))
    return {"orderPublished": True}



# F2: Payment, 5% commission and producer notification (process-f2-payment)
# Form: form-enter-payment-details (cardholderName, cardNumber, cardExpiryDate, cardCvvCode)
#       form-retry-or-cancel (paymentDecision), shows {{paymentFailureReason}}
# Gateways: Approved? (=paymentStatus = "APPROVED"), Too many declines? (=declineCount >= 3)
# Sandbox cards: 4242 4242 4242 4242 approved, 4000 0000 0000 0002 always declined,
#                4000 0000 0000 9995 declined once then approved,
#                4000 0000 0000 0119 gateway outage on the first 2 calls, then approved

async def submit_payment(job: ConnectedJobContext) -> dict[str, object]:
    v = get_vars(job)
    order_id = v.get("orderId") or f"UNKNOWN-{job.process_instance_key}"
    card = "".join(c for c in str(v.get("cardNumber") or "") if c.isdigit())
    masked = mask(card)
    record = store.get_payment(order_id)

    # If this order was already approved, never charge again
    if record["status"] == "APPROVED":
        return {"paymentStatus": "APPROVED", "transactionId": record["transactionId"],
                **{field: None for field in CARD_FIELDS}}

    # Gateway outage -> BPMN error caught by the 'Service down' boundary event
    if card.endswith("0119"):
        record["outageCalls"] += 1
        store.save_payment(record)
        if record["outageCalls"] <= 2:
            audit(job, "PAYMENT_GATEWAY_DOWN", f"{order_id} call {record['outageCalls']}", order_id)
            raise JobError(error_code="PAYMENT_SERVICE_UNAVAILABLE",
                           message="Sandbox payment gateway timed out")

    declined_before = any(not a["approved"] for a in record["attempts"])
    cvv = str(v.get("cardCvvCode") or "").strip()
    if len(card) < 12 or not luhn_ok(card):
        reason = "Card number is not valid"
    elif not expiry_ok(v.get("cardExpiryDate")):
        reason = "Card has expired or the expiry date is not MM/YY"
    elif not cvv.isdigit() or len(cvv) not in (3, 4):
        reason = "Security code is not valid"
    elif card.endswith("0002"):
        reason = "Card declined by issuer"
    elif card.endswith("9995") and not declined_before:
        reason = "Insufficient funds"
    else:
        reason = None

    amount = pence(v.get("totalAmount"))
    record["attempts"].append({"at": store.now_iso(), "amount": amount, "approved": reason is None,
                               "reason": reason or "Approved", "maskedCard": masked})

    if reason:
        decline_count = int(v.get("declineCount") or 0) + 1
        record.update(status="DECLINED", maskedCard=masked)
        store.save_payment(record)
        audit(job, "PAYMENT_DECLINED", f"{order_id} {masked} {reason}", order_id)
        # Card details are kept for now so the retry form can show them again
        return {
            "paymentStatus": "DECLINED",
            "declineCount": decline_count,
            "maskedCard": masked,
            "paymentFailureReason": f"{reason} (attempt {decline_count} of 3).",
        }

    transaction_id = f"TXN-{uuid.uuid4().hex[:10].upper()}"
    record.update(status="APPROVED", transactionId=transaction_id, amount=amount,
                  maskedCard=masked, approvedAt=store.now_iso())
    store.save_payment(record)
    revision = store.update_order(order_id, status="PAID", transactionId=transaction_id)
    audit(job, "PAYMENT_APPROVED", f"{order_id} {gbp(amount)} {masked} {transaction_id}", order_id, revision)
    return {
        "paymentStatus": "APPROVED",
        "transactionId": transaction_id,
        "maskedCard": masked,
        "paymentFailureReason": None,
        "orderRevision": revision,
        **{field: None for field in CARD_FIELDS},  # forget the card once it has been used
    }


async def release_stock(job: ConnectedJobContext) -> dict[str, object]:
    """Compensation when payment fails, times out or the customer cancels."""
    v = get_vars(job)
    if v.get("paymentDecision") == "cancel":
        reason = "CUSTOMER_CANCELLED"
    elif int(v.get("declineCount") or 0) >= 3:
        reason = "TOO_MANY_DECLINES"
    else:
        reason = "TIMED_OUT"

    order_id = v.get("orderId")
    store.release_reservation(v.get("reservationId"), reason)
    revision = store.update_order(order_id, status="PAYMENT_FAILED", failureReason=reason)
    body = (f"Order {order_id} was not placed ({reason.replace('_', ' ').lower()}). "
            "No money was taken and the items were released.")
    queue_notice(job, order_id, v.get("customerEmail") or "customer", "ORDER_NOT_PLACED", body)
    audit(job, "STOCK_RELEASED", f"{order_id} {reason}", order_id, revision)
    return {"orderStatus": "PAYMENT_FAILED", "failureReason": reason,
            "customerNoticeQueued": True, "orderRevision": revision,
            **{field: None for field in CARD_FIELDS}}


async def update_inventory(job: ConnectedJobContext) -> dict[str, object]:
    """Stock was already taken off at reservation; this makes it permanent."""
    v = get_vars(job)
    committed = store.commit_reservation(v.get("reservationId"))
    if not committed and store.get_reservation(v.get("reservationId")) is None:
        job.log.warning(f'Reservation {v.get("reservationId")} not found; nothing to commit')
        return {"inventoryUpdated": False}
    audit(job, "INVENTORY_UPDATED", v.get("reservationId"), v.get("orderId"))
    return {"inventoryUpdated": True}


async def confirm_order(job: ConnectedJobContext) -> dict[str, object]:
    v = get_vars(job)
    order_id = v.get("orderId")
    revision = store.update_order(order_id, status="CONFIRMED")
    recipient = v.get("customerEmail") or "customer"
    body = (f'Order {order_id} confirmed. Paid {gbp(v.get("totalAmount"))} '
            f'(ref {v.get("transactionId")}).\n{v.get("orderSummary") or ""}')
    queue_notice(job, order_id, recipient, "ORDER_CONFIRMATION", body)
    audit(job, "ORDER_CONFIRMED", order_id, order_id, revision)
    # 'queued', not 'notified': a sandbox notice is not proof that the customer received it
    return {"orderStatus": "CONFIRMED", "customerNoticeQueued": True, "orderRevision": revision}


async def notify_producers(job: ConnectedJobContext) -> dict[str, object]:
    """Send task, multi-instance over producerSettlements (one job per 'settlement')."""
    v = get_vars(job)
    settlement = v["settlement"]
    producer = settlement["producer"]
    prepare_by = (datetime.now(timezone.utc) + PRODUCER_LEAD_TIME).strftime("%a %d %b %H:%M UTC")
    body = (f'New order {v.get("orderId")} worth {gbp(settlement["total"])}. '
            f'Your amount after the 5% commission: {gbp(settlement["producerAmount"])}. '
            f"Please have it ready by {prepare_by} (48-hour lead time).")
    queue_notice(job, v.get("orderId"), producer["email"], "PRODUCER_ORDER", body)
    audit(job, "PRODUCER_NOTICE_QUEUED", f'{v.get("orderId")} {producer["producerId"]}', v.get("orderId"))
    return {}


async def alert_operator(job: ConnectedJobContext) -> dict[str, object]:
    """Send task on the 'no retries left' path: the payment service stayed down, so the Marketplace Operator is told."""
    v = get_vars(job)
    order_id = v.get("orderId")
    attempts = int(v.get("retryCount") or 0)
    body = (f"Payment service unavailable for order {order_id} after {attempts} attempt(s). "
            "The customer's stock reservation is being released. Please check the payment service.")
    queue_notice(job, order_id, OPERATOR_EMAIL, "OPERATOR_ALERT", body)
    audit(job, "OPERATOR_ALERTED", f"{order_id} payment service down after {attempts} attempt(s)", order_id)
    return {"operatorAlerted": True}


async def record_commission(job: ConnectedJobContext) -> dict[str, object]:
    """Writes one ledger entry per producer, rounded to whole pence."""
    v = get_vars(job)
    order_id = v.get("orderId")
    total_commission = 0
    for settlement in v.get("producerSettlements") or []:
        commission = pence(settlement["commission"])
        store.record_commission(order_id, settlement["producer"]["producerId"],
                                settlement["producer"]["name"], pence(settlement["total"]), commission)
        total_commission += commission
    audit(job, "COMMISSION_RECORDED", f"{order_id} {gbp(total_commission)}", order_id)
    return {"totalCommission": total_commission, "commissionRecorded": True}



# Registration: job type -> (handler, variables the job is allowed to fetch)
# fetch_variables keeps each job to the data it needs (data minimisation), so for
# example Notify Producers never receives the card number.

WORKERS = {
    # Authenticate Customer sub-process
    "job-check-credentials": (check_credentials, ["email", "password", "loginAttempts"]),
    "job-create-account": (create_account, ["fname", "lname", "email", "password"]),
    # F1: Checkout
    "job-load-catalogue": (load_catalogue, ["basket"]),
    "job-update-basket-summary": (update_basket_summary, ["catalogueItems", "catalogueOrder", "productIndex",
                                                           "categoryFilter", "searchText", "basketItems", "basketOrder", "basket"]),
    "job-check-stock": (check_stock, ["basket", "basketDecision", "updatedBasket"]),
    "job-show-unavailable-items": (show_unavailable_items, ["basket", "unavailableItems"]),
    "job-identify-producers": (identify_producers, ["basket"]),
    "job-prepare-order-summary": (prepare_order_summary, ["producers", "deliveryOptions", "deliveryChoice", "deliveryAddress"]),
    "job-reserve-stock": (reserve_stock, ["basket"]),
    "job-create-order": (create_order, ["customerId", "reservationId", "deliveryChoice", "deliveryAddress",
                                         "totalAmount", "basket"]),
    "job-split-by-producer": (split_by_producer, ["orderId", "producers"]),
    "job-publish-order-ready": (publish_order_ready, [
        "orderId", "customerId", "customerName", "customerEmail", "producerOrders",
        "reservationId", "deliveryChoice", "totalAmount", "orderSummary", "orderRevision"]),
    # F2: Payment, Commission and Producer Notification
    "job-submit-payment": (submit_payment, [
        "orderId", "cardNumber", "cardExpiryDate", "cardCvvCode", "declineCount", "totalAmount"]),
    "job-release-stock": (release_stock, [
        "orderId", "reservationId", "paymentDecision", "declineCount", "customerEmail"]),
    "job-update-inventory": (update_inventory, ["orderId", "reservationId"]),
    "job-confirm-order": (confirm_order, [
        "orderId", "customerEmail", "totalAmount", "transactionId", "orderSummary"]),
    "job-notify-producers": (notify_producers, ["orderId", "settlement"]),
    "job-alert-operator": (alert_operator, ["orderId", "retryCount"]),
    "job-record-commission": (record_commission, ["orderId", "producerSettlements"]),
}


def register_workers(client: CamundaAsyncClient) -> None:
    for job_type, (callback, variables) in WORKERS.items():
        client.create_job_worker(
            config=WorkerConfig(
                job_type=job_type,
                job_timeout_milliseconds=10_000,
                max_concurrent_jobs=5,
                fetch_variables=variables,
                worker_name=f"{job_type}-worker",
            ),
            callback=callback,
            execution_strategy="async",
        )