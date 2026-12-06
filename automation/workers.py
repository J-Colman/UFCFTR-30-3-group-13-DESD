"""
Camunda 8 job workers for the Bristol Regional Food Network marketplace (Group 13, Case 2).

One handler per job type in the three deployed processes:
  * process-auth-customer  (models/camunda/bpmn/sub-processes/bpmn-authenticate-customer.bpmn)
  * process-f1-checkout    (models/camunda/bpmn/operational-bpmn-f1-checkout.bpmn)
  * process-f2-payment     (models/camunda/bpmn/operational-bpmn-f2-payment.bpmn)

Each handler reads process variables, does the business logic against the sandbox
store in catalogue.py, and returns the variables the next gateway or task needs.
Business errors are raised as JobError with the exact errorCode caught in the BPMN.

Money is always in pence (integers). Card numbers, CVVs and passwords are overwritten
with null as soon as they are no longer needed, and only masked card numbers are kept.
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

<<<<<<< HEAD
import catalogue as db

CARD_FIELDS = ("cardNumber", "cardCvvCode", "cardExpiryDate")
PRODUCER_LEAD_TIME = timedelta(hours=48)  # case study: producers need at least 48 hours


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
=======
ACCOUNTS = {
    "test@example.com": {
        "password": "Password1",
        "customerId": "cust-test0001"
    }
}
>>>>>>> 2b67fd3045c01d9c51baa3472bb681fddde37b89

def get_vars(job: ConnectedJobContext) -> dict:
    return job.variables.to_dict()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def pence(value) -> int:
    """Round any number (e.g. 22.5 from the FEEL 5% script) to whole pence, half up."""
    return int(Decimal(str(value or 0)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def gbp(value_in_pence) -> str:
    return f"£{pence(value_in_pence) / 100:,.2f}"


def audit(job: ConnectedJobContext, event: str, detail: str = "") -> None:
    """Append-only audit trail (backlog R15). No card numbers or passwords ever go in here."""
    db.AUDIT.append({
        "at": now_iso(),
        "processInstance": str(job.process_instance_key),
        "element": job.element_id,
        "event": event,
        "detail": detail,
    })
    job.log.info(f"[audit] {event} {detail}")


def print_audit() -> None:
    """Print the audit trail; call from a Python shell at the end of the demo."""
    for entry in db.AUDIT:
        print(f'{entry["at"]}  {entry["event"]:<22} {entry["detail"]}')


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


# ---------------------------------------------------------------------------
# Authenticate Customer sub-process (process-auth-customer)
# Forms: form-login-or-signup (accountChoice), form-login (email, password),
#        form-signup (fname, lname, email, password)
# Gateways: Valid? (=credentialsValid = true), Too many attempts? (=loginAttempts >= 3)
# ---------------------------------------------------------------------------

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
<<<<<<< HEAD
    attempts = int(v.get("loginAttempts") or 0)
    account = db.ACCOUNTS.get(email)

    if account and db.password_matches(account, v.get("password") or ""):
        audit(job, "LOGIN_SUCCEEDED", account["customerId"])
        return _logged_in(account, attempts)

    # Failed: count it and let the model's "Too many attempts?" gateway decide.
    # The gateway (=loginAttempts >= 3) throws AUTH_FAILED, so the modelled path is the one taken.
    attempts += 1
    audit(job, "LOGIN_FAILED", f"attempt {attempts}")
    return {
        "credentialsValid": False,
        "loggedIn": False,
        "loginAttempts": attempts,
        "password": None,
        "authMessage": f"Email or password not recognised (attempt {attempts} of 3).",
=======
    password = v.get("password") or ""
    attempts = (v.get("loginAttempts") or 0) + 1

    job.log.info(f"Processing check-credentials job: {job.job_key}")

    account = ACCOUNTS.get(email)
    valid = account is not None and account.get("password") == password

    if valid:
        job.log.info(f"Login successful for customer {account['customerId']} (attempt {attempts})")
        return {
            "credentialsValid": True,
            "loginAttempts": attempts,
            "customerId": account["customerId"],
            "loggedIn": True,
        }

    job.log.info(f"Login failed (attempt {attempts})")
    return {
        "credentialsValid": False,
        "loginAttempts": attempts
>>>>>>> 2b67fd3045c01d9c51baa3472bb681fddde37b89
    }


async def create_account(job: ConnectedJobContext) -> dict[str, object]:
<<<<<<< HEAD
    v = get_vars(job)
    email = str(v.get("email") or "").strip().lower()
    name = f'{str(v.get("fname") or "").strip()} {str(v.get("lname") or "").strip()}'.strip()

    existing = db.ACCOUNTS.get(email)
    if existing:
        # The model goes straight from Create Account to "Authenticated", so a duplicate
        # can only continue if it is really the same person; otherwise stop the checkout.
        if db.password_matches(existing, v.get("password") or ""):
            audit(job, "LOGIN_SUCCEEDED", f'{existing["customerId"]} (signed up again)')
            return _logged_in(existing, 0)
        audit(job, "SIGNUP_REJECTED", "email already registered")
        raise JobError(error_code="AUTH_FAILED",
                       message="An account with this email already exists.")

    account = db.add_account(email, v.get("password") or "", name)
    audit(job, "ACCOUNT_CREATED", account["customerId"])
    return _logged_in(account, 0)
=======
    job.log.info(f"Processing cratng-account job: {job.job_key}")

    fname = job.variables.to_dict().get("fname")
    lname = job.variables.to_dict().get("lname")
    email = job.variables.to_dict().get("email")
    password = job.variables.to_dict().get("pass")

    job.log.info(f"variables for creating an account = {fname,lname,email, password}")
    job.log.info(f"account created: {job.job_key}")
    return {}
>>>>>>> 2b67fd3045c01d9c51baa3472bb681fddde37b89


# ---------------------------------------------------------------------------
# F1: Multi-vendor order assembly, stock validation and checkout (process-f1-checkout)
# ---------------------------------------------------------------------------

def _basket_from(v: dict) -> list[dict]:
    """The basket built by the add-to-basket output mapping, or (if that mapping is not
    set up yet) the single product chosen on the last add-to-basket form."""
    basket = v.get("basket")
    if not basket and v.get("productId"):
        basket = [{"productId": v["productId"], "quantity": v.get("quantity") or 1}]
    merged: dict[str, dict] = {}
    for line in basket or []:
        product_id = line.get("productId")
        quantity = int(line.get("quantity") or 0)
        if not product_id or quantity <= 0:
            continue
        if product_id in merged:
            merged[product_id]["quantity"] += quantity
        else:
            merged[product_id] = {"productId": product_id, "quantity": quantity}
    return list(merged.values())


async def check_stock(job: ConnectedJobContext) -> dict[str, object]:
<<<<<<< HEAD
    """Gateway 'Stock Available?': =stockStatus = "EMPTY" / ="PARTIAL" / default (all available)."""
    v = get_vars(job)
    basket = _basket_from(v)
    # After 'Continue' on Amend Basket, use the cut-down basket. This stops the PARTIAL loop.
    if v.get("basketDecision") == "continue" and v.get("updatedBasket") is not None:
        basket = v["updatedBasket"]  # may be [] if nothing is left -> EMPTY -> 'Basket Empty' end

    unavailable = []
    for line in basket:
        product = db.PRODUCTS.get(line["productId"])
        available = product["stock"] if product else 0
        if available < line["quantity"]:
            unavailable.append({
                "productId": line["productId"],
                "name": product["name"] if product else line["productId"],
                "requested": line["quantity"],
                "available": available,
            })

    status = "EMPTY" if not basket else "PARTIAL" if unavailable else "ALL_AVAILABLE"
    audit(job, "STOCK_CHECKED", f"{status}, {len(basket)} line(s)")
    return {
        "basket": basket,
        "stockStatus": status,
        "unavailableItems": unavailable,
        "updatedBasket": None,
        "basketDecision": None,  # so an old 'continue' is not reused on a later loop
    }
=======
    job.log.info(f"Processing check-inventory job: {job.job_key}")
    item = job.variables.to_dict().get("item") or "default-item"
    job.log.info(f"Checking inventory for item: {item}")
    # Simulate checking inventory
    await asyncio.sleep(2)
    job.log.info(f"check-inventory job completed: {job.job_key}")
    return {"item": f"{item} allocated"}
>>>>>>> 2b67fd3045c01d9c51baa3472bb681fddde37b89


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
        f'{u["name"]}: you asked for {u["requested"]}, {u["available"]} available'
        for u in short.values()
    )
    return {"updatedBasket": updated, "unavailableMessage": message}


async def identify_producers(job: ConnectedJobContext) -> dict[str, object]:
<<<<<<< HEAD
    """Groups the basket by producer. 'producers' is the input collection of the
    Determine Delivery Options DMN (each element needs offersDelivery)."""
    groups: dict[str, dict] = {}
    for line in get_vars(job).get("basket") or []:
        product = db.PRODUCTS[line["productId"]]
        producer = db.PRODUCERS[product["producerId"]]
        group = groups.setdefault(producer["producerId"], {
            "producerId": producer["producerId"],
            "name": producer["name"],
            "email": producer["email"],
            "offersDelivery": producer["offersDelivery"],
            "items": [],
            "subtotal": 0,
        })
        line_total = product["unitPrice"] * int(line["quantity"])
        group["items"].append({
            "productId": product["productId"],
            "name": product["name"],
            "quantity": int(line["quantity"]),
            "unitPrice": product["unitPrice"],
            "lineTotal": line_total,
        })
        group["subtotal"] += line_total
    producers = list(groups.values())
    audit(job, "PRODUCERS_IDENTIFIED", ", ".join(p["name"] for p in producers))
    return {"producers": producers}
=======
    job.log.info(f"identifying producers..: {job.job_key}")
    order = job.variables.to_dict().get("order") or "default-item"
    job.log.info(f"Identifying producers for order: {order}")
    # simulate calcualting producers
    await asyncio.sleep(2)
    job.log.info(f"identify producers job completed: {job.job_key}")
    return {}


async def determine_delivery_options(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info(f"calculating shipping..: {job.job_key}")
    order = job.variables.to_dict().get("order") or "default-item"
    job.log.info(f"Identifying producers for order: {order}")
    # simulate calcualting producers
    await asyncio.sleep(2)
    job.log.info(f"calculating shipping job completed: {job.job_key}")
    return {}
>>>>>>> 2b67fd3045c01d9c51baa3472bb681fddde37b89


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
        fee = db.DELIVERY_FEE if method == "delivery" else 0
        producer_total = producer["subtotal"] + fee
        producers.append({**producer, "deliveryMethod": method, "deliveryFee": fee, "total": producer_total})
        total += producer_total

        items = ", ".join(f'{item["name"]} x{item["quantity"]}' for item in producer["items"])
        fee_text = f" + {gbp(fee)} delivery" if fee else ""
        lines.append(f'- **{producer["name"]}** ({method}): {items} = {gbp(producer["subtotal"])}{fee_text}')

    summary = "\n".join(lines) + f"\n\n**Total to pay: {gbp(total)}**"
    return {"producers": producers, "totalAmount": total, "orderSummary": summary}


async def reserve_stock(job: ConnectedJobContext) -> dict[str, object]:
<<<<<<< HEAD
    """All-or-nothing reservation. STOCK_UNAVAILABLE -> boundary 'Stock changed, re-check'."""
    reservation_id = f"RES-{job.process_instance_key}"  # same id if the job is retried
    existing = db.RESERVATIONS.get(reservation_id)
    if existing and existing["status"] == "RESERVED":
        return {"reservationId": reservation_id}

    basket = get_vars(job).get("basket") or []
    short = [line["productId"] for line in basket
             if db.PRODUCTS[line["productId"]]["stock"] < int(line["quantity"])]
    if short:
        audit(job, "STOCK_UNAVAILABLE", ", ".join(short))
        raise JobError(error_code="STOCK_UNAVAILABLE",
                       message=f"Stock changed for {', '.join(short)}")

    for line in basket:
        db.PRODUCTS[line["productId"]]["stock"] -= int(line["quantity"])
    db.RESERVATIONS[reservation_id] = {"status": "RESERVED", "lines": basket, "reservedAt": now_iso()}
    audit(job, "STOCK_RESERVED", reservation_id)
    return {"reservationId": reservation_id}


async def create_order(job: ConnectedJobContext) -> dict[str, object]:
    v = get_vars(job)
    order_id = f"ORD-{job.process_instance_key}"  # idempotent: a retry returns the same order
    if order_id not in db.ORDERS:
        db.ORDERS[order_id] = {
            "orderId": order_id,
            "status": "PENDING_PAYMENT",
            "createdAt": now_iso(),
            "customerId": v.get("customerId"),
            "reservationId": v.get("reservationId"),
            "deliveryChoice": v.get("deliveryChoice"),
            "totalAmount": v.get("totalAmount"),
            "basket": v.get("basket"),
        }
        audit(job, "ORDER_CREATED", f'{order_id} {gbp(v.get("totalAmount"))}')
    return {"orderId": order_id, "orderStatus": "PENDING_PAYMENT"}
=======
    job.log.info(f"reserving stock..: {job.job_key}")
    order = job.variables.to_dict().get("order") or "default-item"
    job.log.info(f"reserving stock for order: {order}")
    # simulate calcualting producers
    await asyncio.sleep(2)
    job.log.info(f"reserving stock completed: {job.job_key}")
    return {}


async def create_order(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info(f"creating order..: {job.job_key}")
    order = job.variables.to_dict().get("order") or "default-item"
    job.log.info(f"creating order for order: {order}")
    # simulate calcualting producers
    await asyncio.sleep(2)
    job.log.info(f"creating order completed: {job.job_key}")
    return {}
>>>>>>> 2b67fd3045c01d9c51baa3472bb681fddde37b89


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

    if order_id in db.ORDERS:
        db.ORDERS[order_id]["producerOrders"] = producer_orders
    audit(job, "ORDER_SPLIT", f"{order_id} into {len(producer_orders)} producer order(s)")
    return {"producerOrders": producer_orders}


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
    audit(job, "ORDER_READY_PUBLISHED", order_id)
    return {"orderPublished": True}


# ---------------------------------------------------------------------------
# F2: Payment, 5% commission and producer notification (process-f2-payment)
# Form: form-enter-payment-details (cardholderName, cardNumber, cardExpiryDate, cardCvvCode)
#       form-retry-or-cancel (paymentDecision), shows {{paymentFailureReason}}
# Gateways: Approved? (=paymentStatus = "APPROVED"), Too many declines? (=declineCount >= 3)
# Sandbox cards: 4242 4242 4242 4242 approved, 4000 0000 0000 0002 always declined,
#                4000 0000 0000 9995 declined once then approved,
#                4000 0000 0000 0119 gateway outage on the first 2 calls, then approved
# ---------------------------------------------------------------------------

async def submit_payment(job: ConnectedJobContext) -> dict[str, object]:
    v = get_vars(job)
    order_id = v.get("orderId") or f"UNKNOWN-{job.process_instance_key}"
    card = "".join(c for c in str(v.get("cardNumber") or "") if c.isdigit())
    masked = mask(card)
    record = db.PAYMENTS.setdefault(order_id, {
        "orderId": order_id, "status": None, "attempts": [], "outageCalls": 0,
    })

    # Idempotent: if this order was already approved, never charge again
    if record["status"] == "APPROVED":
        return {"paymentStatus": "APPROVED", "transactionId": record["transactionId"],
                **{field: None for field in CARD_FIELDS}}

    # Gateway outage -> BPMN error caught by the 'Service down' boundary event
    if card.endswith("0119"):
        record["outageCalls"] += 1
        if record["outageCalls"] <= 2:
            audit(job, "PAYMENT_GATEWAY_DOWN", f"{order_id} call {record['outageCalls']}")
            raise JobError(error_code="PAYMENT_SERVICE_UNAVAILABLE",
                           message="Sandbox payment gateway timed out")

    declined_before = any(not a["approved"] for a in record["attempts"])
    if len(card) < 12 or not luhn_ok(card):
        reason = "Card number is not valid"
    elif not expiry_ok(v.get("cardExpiryDate")):
        reason = "Card has expired or the expiry date is not MM/YY"
    elif not str(v.get("cardCvvCode") or "").isdigit() or len(str(v.get("cardCvvCode"))) not in (3, 4):
        reason = "Security code is not valid"
    elif card.endswith("0002"):
        reason = "Card declined by issuer"
    elif card.endswith("9995") and not declined_before:
        reason = "Insufficient funds"
    else:
        reason = None

    amount = pence(v.get("totalAmount"))
    record["attempts"].append({"at": now_iso(), "amount": amount, "approved": reason is None,
                               "reason": reason or "Approved", "maskedCard": masked})

    if reason:
        decline_count = int(v.get("declineCount") or 0) + 1
        record["status"] = "DECLINED"
        audit(job, "PAYMENT_DECLINED", f"{order_id} {masked} {reason}")
        # Card details are kept for now: the 'Retry' path goes straight back to Submit Payment
        return {
            "paymentStatus": "DECLINED",
            "declineCount": decline_count,
            "maskedCard": masked,
            "paymentFailureReason": f"{reason} (attempt {decline_count} of 3).",
        }

    transaction_id = f"TXN-{uuid.uuid4().hex[:10].upper()}"
    record.update(status="APPROVED", transactionId=transaction_id, amount=amount,
                  maskedCard=masked, approvedAt=now_iso())
    audit(job, "PAYMENT_APPROVED", f"{order_id} {gbp(amount)} {masked} {transaction_id}")
    return {
        "paymentStatus": "APPROVED",
        "transactionId": transaction_id,
        "maskedCard": masked,
        "paymentFailureReason": None,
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

    reservation = db.RESERVATIONS.get(v.get("reservationId"))
    if reservation and reservation["status"] == "RESERVED":
        for line in reservation["lines"]:
            db.PRODUCTS[line["productId"]]["stock"] += int(line["quantity"])
        reservation.update(status="RELEASED", releasedAt=now_iso(), reason=reason)

    order = db.ORDERS.get(v.get("orderId"))
    if order:
        order.update(status="PAYMENT_FAILED", failureReason=reason)

    audit(job, "STOCK_RELEASED", f'{v.get("orderId")} {reason}')
    job.log.info(f'Email to {v.get("customerEmail") or "customer"}: order {v.get("orderId")} was not '
                 f"placed. No money was taken and the items were released.")
    return {"orderStatus": "PAYMENT_FAILED", "failureReason": reason,
            **{field: None for field in CARD_FIELDS}}


async def update_inventory(job: ConnectedJobContext) -> dict[str, object]:
    """Stock was already taken off at reservation; this makes it permanent."""
    v = get_vars(job)
    reservation = db.RESERVATIONS.get(v.get("reservationId"))
    if reservation is None:
        # Happens only if the workers were restarted between F1 and F2 (memory store)
        job.log.warning(f'Reservation {v.get("reservationId")} not found; nothing to commit')
        return {"inventoryUpdated": False}
    if reservation["status"] == "RESERVED":
        reservation.update(status="COMMITTED", committedAt=now_iso())
    audit(job, "INVENTORY_UPDATED", v.get("reservationId"))
    return {"inventoryUpdated": True}


async def confirm_order(job: ConnectedJobContext) -> dict[str, object]:
    v = get_vars(job)
    order = db.ORDERS.get(v.get("orderId"))
    if order:
        order.update(status="CONFIRMED", paidAt=now_iso(), transactionId=v.get("transactionId"))
    job.log.info(
        f'Email to {v.get("customerEmail") or "customer"}: order {v.get("orderId")} confirmed. '
        f'Paid {gbp(v.get("totalAmount"))} (ref {v.get("transactionId")}).\n{v.get("orderSummary") or ""}'
    )
    audit(job, "ORDER_CONFIRMED", v.get("orderId"))
    return {"orderStatus": "CONFIRMED", "customerNotified": True}


async def notify_producers(job: ConnectedJobContext) -> dict[str, object]:
    """Send task, multi-instance over producerSettlements (one job per 'settlement')."""
    v = get_vars(job)
    settlement = v["settlement"]
    producer = settlement["producer"]
    prepare_by = (datetime.now(timezone.utc) + PRODUCER_LEAD_TIME).strftime("%a %d %b %H:%M UTC")
    job.log.info(
        f'Email to {producer["email"]}: new order {v.get("orderId")} worth {gbp(settlement["total"])}. '
        f'Your amount after the 5% commission: {gbp(settlement["producerAmount"])}. '
        f"Please have it ready by {prepare_by} (48-hour lead time)."
    )
    audit(job, "PRODUCER_NOTIFIED", f'{v.get("orderId")} {producer["producerId"]}')
    return {}


<<<<<<< HEAD
async def record_commission(job: ConnectedJobContext) -> dict[str, object]:
    """Writes one ledger entry per producer, rounded to whole pence."""
    v = get_vars(job)
    order_id = v.get("orderId")
    total_commission = 0
    for settlement in v.get("producerSettlements") or []:
        producer_id = settlement["producer"]["producerId"]
        commission = pence(settlement["commission"])
        key = f"{order_id}-{producer_id}"
        db.COMMISSION_LEDGER.setdefault(key, {  # setdefault: a retried job writes nothing twice
            "orderId": order_id,
            "producerId": producer_id,
            "producerName": settlement["producer"]["name"],
            "orderValue": pence(settlement["total"]),
            "commission": commission,
            "producerAmount": pence(settlement["total"]) - commission,
            "recordedAt": now_iso(),
        })
        total_commission += commission
    audit(job, "COMMISSION_RECORDED", f"{order_id} {gbp(total_commission)}")
    return {"totalCommission": total_commission, "commissionRecorded": True}


# ---------------------------------------------------------------------------
# Registration: job type -> (handler, variables the job is allowed to fetch)
# fetch_variables keeps each job to the data it needs (data minimisation), so for
# example Notify Producers never receives the card number.
# ---------------------------------------------------------------------------

WORKERS = {
    # Authenticate Customer sub-process
    "job-check-credentials": (check_credentials, ["email", "password", "loginAttempts"]),
    "job-create-account": (create_account, ["fname", "lname", "email", "password"]),
    # F1: Checkout
    "job-check-stock": (check_stock, ["basket", "productId", "quantity", "basketDecision", "updatedBasket"]),
    "job-show-unavailable-items": (show_unavailable_items, ["basket", "unavailableItems"]),
    "job-identify-producers": (identify_producers, ["basket"]),
    "job-prepare-order-summary": (prepare_order_summary, ["producers", "deliveryOptions", "deliveryChoice"]),
    "job-reserve-stock": (reserve_stock, ["basket"]),
    "job-create-order": (create_order, ["customerId", "reservationId", "deliveryChoice", "totalAmount", "basket"]),
    "job-split-by-producer": (split_by_producer, ["orderId", "producers"]),
    "job-publish-order-ready": (publish_order_ready, [
        "orderId", "customerId", "customerName", "customerEmail", "producerOrders",
        "reservationId", "deliveryChoice", "totalAmount", "orderSummary"]),
    # F2: Payment, Commission and Producer Notification
    "job-submit-payment": (submit_payment, [
        "orderId", "cardNumber", "cardExpiryDate", "cardCvvCode", "declineCount", "totalAmount"]),
    "job-release-stock": (release_stock, [
        "orderId", "reservationId", "paymentDecision", "declineCount", "customerEmail"]),
    "job-update-inventory": (update_inventory, ["reservationId"]),
    "job-confirm-order": (confirm_order, [
        "orderId", "customerEmail", "totalAmount", "transactionId", "orderSummary"]),
    "job-notify-producers": (notify_producers, ["orderId", "settlement"]),
    "job-record-commission": (record_commission, ["orderId", "producerSettlements"]),
=======
async def submit_payment(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def release_stock(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info(f"releasing stock..: {job.job_key}")
    order = job.variables.to_dict().get("order") or "default-item"
    job.log.info(f"releasing stock for order: {order}")
    # simulate calcualting producers
    await asyncio.sleep(2)
    job.log.info(f"releasing stock completed: {job.job_key}")
    return {}


async def update_inventory(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info(f"updating inventory..: {job.job_key}")
    items = job.variables.to_dict().get("items") or "default-item"
    order = job.variables.to_dict().get("order")
    job.log.info(f"updating inventory for order: {order}")
    job.log.info(f"updating inventory listings for items: {items}")
    # simulate calcualting producers
    await asyncio.sleep(2)
    job.log.info(f"items : {job.job_key}")
    return {}


async def confirm_order(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info(f"confirming order..: {job.job_key}")
    order = job.variables.to_dict().get("order") or "default-item"
    job.log.info(f"confirming order: {order}")
    # simulate calcualting producers
    await asyncio.sleep(2)
    job.log.info(f"confirmed order: {job.job_key}")
    return {}


async def notify_producers(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info(f"notifying producers..: {job.job_key}")
    # simulate calcualting producers
    await asyncio.sleep(2)
    job.log.info(f"producers notified! job: {job.job_key}")
    return {}

async def record_commission(job: ConnectedJobContext) -> dict[str, object]:
    return {}




WORKERS = {
    # Authenticate Customer Sub-Process
    "job-check-credentials": check_credentials,
    "job-create-account": create_account,
    # F1: Checkout
    "job-check-stock": check_stock,
    "job-show-unavailable-items": show_unavailable_items,
    "job-identify-producers": identify_producers,
    "job-prepare-order-summary": prepare_order_summary,
    "job-reserve-stock": reserve_stock,
    "job-create-order": create_order,
    "job-split-by-producer": split_by_producer,
    "job-publish-order-ready": publish_order_ready,
    # F2: Payment, Commission and Producer Notification
    "job-submit-payment": submit_payment,
    "job-release-stock": release_stock,
    "job-update-inventory": update_inventory,
    "job-confirm-order": confirm_order,
    "job-notify-producers": notify_producers,
    "job-record-commission": record_commission,
>>>>>>> 2b67fd3045c01d9c51baa3472bb681fddde37b89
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