"""Job handlers for F2 - Process_so5xmd2 (f2-payment.bpmn).

Variable contract (from the group's model and forms):
  producerOrders        from F1; the FEEL script task turns each into a settlement
                        {producer, total, commission (5 %), producerAmount (95 %)}
  producerSettlements   output collection of that script task
  cardholderName, cardNumber, cardExpiryDate, cardCvvCode   enter-payment-details-0r9yxm2
  paymentStatus         'Approved?'            (=paymentStatus = "APPROVED")
  declineCount          'Too many declines?'   (=declineCount >= 3)
  paymentFailureReason  shown on Form_0ytiovc
  paymentDecision       Form_0ytiovc -> 'Retry?' (=paymentDecision = "retry")
"""
from .common import ProcessError, gbp, money, to_float
from .payment_gateway import PaymentServiceUnavailable, SandboxPaymentGateway
from .store import now_iso

CARD_FIELDS = ("cardNumber", "cardCvvCode", "cardExpiryDate")


def submit_payment(v, ctx):
    """submit-payment. Outage -> BPMN error PAYMENT_SERVICE_UNAVAILABLE ('Service down').
    The retry form has no card fields, so card details are kept until the payment ends
    (approved here, or cleared by release-stock)."""
    try:
        result = SandboxPaymentGateway(ctx.store).charge(
            v["orderId"], v.get("orderTotal"), v.get("cardholderName"), v.get("cardNumber"),
            v.get("cardExpiryDate"), v.get("cardCvvCode"))
    except PaymentServiceUnavailable as exc:
        raise ProcessError("PAYMENT_SERVICE_UNAVAILABLE", str(exc))

    if result.approved:
        out = {"paymentStatus": "APPROVED", "paymentReference": result.reference,
               "maskedCard": result.masked_card, "paymentFailureReason": None}
        out.update({f: None for f in CARD_FIELDS})
        return out
    declines = int(v.get("declineCount") or 0) + 1
    return {"paymentStatus": "DECLINED", "declineCount": declines, "maskedCard": result.masked_card,
            "paymentFailureReason": f"{result.reason} (attempt {declines} of 3)."}


def release_stock(v, ctx):
    """release-stock: compensates F1's reservation when payment fails, times out or is cancelled."""
    if v.get("paymentDecision") == "cancel":
        reason = "CUSTOMER_CANCELLED"
    elif int(v.get("declineCount") or 0) >= 3:
        reason = "TOO_MANY_DECLINES"
    else:
        reason = "PAYMENT_TIMED_OUT"
    with ctx.store.tx() as tx:
        res = tx.get("reservations", v.get("reservationId"))
        if res and res["status"] == "RESERVED":
            for line in res["lines"]:
                p = tx.get("products", line["productId"])
                p["stock"] = int(p["stock"]) + int(line["quantity"])
                tx.put("products", p["productId"], p)
            res.update(status="RELEASED", releasedAt=now_iso(), reason=reason)
            tx.put("reservations", res["reservationId"], res)
        order = tx.get("orders", v["orderId"])
        if order:
            order.update(status="PAYMENT_FAILED", failureReason=reason)
            tx.put("orders", v["orderId"], order)
        if v.get("customerEmail"):
            tx.send("email", v["customerEmail"], f"Order {v['orderId']} not placed",
                    "We could not take payment, so no money has been taken and the items were released.",
                    dedupe_key=f"failed-{v['orderId']}")
    out = {"orderStatus": "PAYMENT_FAILED", "failureReason": reason}
    out.update({f: None for f in CARD_FIELDS})
    return out


def update_inventory(v, ctx):
    with ctx.store.tx() as tx:
        res = tx.get("reservations", v.get("reservationId"))
        if res is None:
            raise RuntimeError(f"Reservation {v.get('reservationId')} not found")  # incident in Operate
        if res["status"] == "RESERVED":
            res.update(status="COMMITTED", committedAt=now_iso())
            tx.put("reservations", res["reservationId"], res)
    return {"inventoryUpdated": True}


def confirm_order(v, ctx):
    lines = [f'- {i["productName"]} x {i["quantity"]} ({po["producer"]["name"]}, {po["deliveryMethod"]})'
             for po in v.get("producerOrders") or [] for i in po["items"]]
    body = (f"Order {v['orderId']} is confirmed.\n" + "\n".join(lines) +
            f"\nTotal paid: {gbp(v.get('orderTotal'))} (ref {v.get('paymentReference')}).")
    with ctx.store.tx() as tx:
        order = tx.get("orders", v["orderId"])
        order.update(status="CONFIRMED", paidAt=now_iso(), paymentReference=v.get("paymentReference"))
        tx.put("orders", v["orderId"], order)
        tx.send("email", v.get("customerEmail") or "customer", f"Order {v['orderId']} confirmed", body,
                dedupe_key=f"confirm-{v['orderId']}")
    return {"orderStatus": "CONFIRMED"}


def notify_producers(v, ctx):
    """notify-producers: send task, one instance per element of producerSettlements ('settlement')."""
    s = v["settlement"]
    producer = s["producer"]
    with ctx.store.tx() as tx:
        tx.send("producer", producer["email"], f"New order {v['orderId']}",
                f"New order {v['orderId']} worth {gbp(s['total'])}. "
                f"Your amount after 5% commission: {gbp(s['producerAmount'])}.",
                dedupe_key=f"notify-{v['orderId']}-{producer['producerId']}")
    return {}


def record_commission(v, ctx):
    total = money(0)
    with ctx.store.tx() as tx:
        for s in v.get("producerSettlements") or []:
            key = f"{v['orderId']}-{s['producer']['producerId']}"
            if not tx.get("commission_ledger", key):
                tx.put("commission_ledger", key, {
                    "orderId": v["orderId"], "producerId": s["producer"]["producerId"],
                    "producerName": s["producer"]["name"], "total": to_float(money(s["total"])),
                    "commission": to_float(money(s["commission"])),
                    "producerAmount": to_float(money(s["producerAmount"])), "recordedAt": now_iso()})
            total += money(s["commission"])
    return {"commissionTotal": to_float(total)}
