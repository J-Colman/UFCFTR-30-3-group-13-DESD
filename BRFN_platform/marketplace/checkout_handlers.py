"""Job handlers for F1 - process-f1-checkout (f1-checkout.bpmn).

Variable contract (from the group's model and forms):
  basket            [{productId, quantity}]  supplied when the process starts
  loggedIn          gateway 'Logged in?'           (=loggedIn = true)
  nextStep          form-add-to-basket             (=nextStep = "shop")
  basketDecision    form-amend-basket              (=basketDecision = "continue")
  reviewDecision    form-review-order              (=reviewDecision = "confirm" / "amend")
  stockStatus       job-check-stock -> gateway 'Stock Available?'  EMPTY | PARTIAL | ALL_AVAILABLE
  producers         job-identify-producers -> DMN multi-instance (producer.offersDelivery)
  deliveryOptions   output collection of the DMN, e.g. [["collection","delivery"], ["collection"]]
  deliveryMethod    form-choose-delivery-option    collection | delivery
"""
from collections import OrderedDict

from .common import ProcessError, gbp, money, to_float
from .store import now_iso


def _consolidate(basket):
    merged = OrderedDict()
    for line in basket or []:
        pid, qty = line.get("productId"), int(line.get("quantity") or 0)
        if not pid or qty <= 0:
            continue
        if pid in merged:
            merged[pid]["quantity"] += qty
        else:
            merged[pid] = {"productId": pid, "quantity": qty}
    return list(merged.values())


def check_stock(v, ctx):
    """job-check-stock. After 'Continue with updated basket' the basket prepared by
    job-show-unavailable-items (updatedBasket) replaces the old one, then live stock is checked."""
    basket = v.get("basket")
    if v.get("basketDecision") == "continue" and v.get("updatedBasket") is not None:
        basket = v["updatedBasket"]
    basket = _consolidate(basket)

    with ctx.store.tx() as tx:
        products = {p["productId"]: p for p in tx.all("products")}
    unavailable = []
    for line in basket:
        product = products.get(line["productId"])
        available = int(product["stock"]) if product else 0
        line["productName"] = product["name"] if product else line["productId"]
        line["unitPrice"] = to_float(money(product["unitPrice"])) if product else 0.0
        if available < line["quantity"]:
            unavailable.append({"productId": line["productId"], "productName": line["productName"],
                                "requested": line["quantity"], "available": available})

    status = "EMPTY" if not basket else "PARTIAL" if unavailable else "ALL_AVAILABLE"
    return {"basket": basket, "stockStatus": status, "unavailableItems": unavailable, "updatedBasket": None}


def show_unavailable_items(v, ctx):
    """job-show-unavailable-items: prepares the 'updated basket' (quantities cut to what is in stock)
    that the customer accepts with 'Continue with updated basket'."""
    short = {u["productId"]: u for u in v.get("unavailableItems") or []}
    updated = []
    for line in v.get("basket") or []:
        qty = short[line["productId"]]["available"] if line["productId"] in short else line["quantity"]
        if qty > 0:
            updated.append({"productId": line["productId"], "quantity": qty})
    message = "; ".join(f'{u["productName"]}: requested {u["requested"]}, available {u["available"]}'
                        for u in short.values())
    return {"updatedBasket": updated, "unavailableMessage": message}


def identify_producers(v, ctx):
    """job-identify-producers: groups the basket into the 'producers' collection used by the DMN."""
    with ctx.store.tx() as tx:
        producers = {p["producerId"]: p for p in tx.all("producers")}
        products = {p["productId"]: p for p in tx.all("products")}
    groups = OrderedDict()
    for line in v.get("basket") or []:
        product = products[line["productId"]]
        producer = producers[product["producerId"]]
        g = groups.setdefault(producer["producerId"], {
            "producerId": producer["producerId"], "name": producer["name"], "email": producer["email"],
            "offersDelivery": bool(producer["offersDelivery"]), "items": [], "subtotal": money(0)})
        line_total = money(product["unitPrice"]) * int(line["quantity"])
        g["items"].append({"productId": product["productId"], "productName": product["name"],
                           "quantity": int(line["quantity"]), "unitPrice": to_float(money(product["unitPrice"])),
                           "lineTotal": to_float(line_total)})
        g["subtotal"] += line_total
    total = sum((g["subtotal"] for g in groups.values()), money(0))
    for g in groups.values():
        g["subtotal"] = to_float(g["subtotal"])
    return {"producers": list(groups.values()), "itemSubtotal": to_float(total)}


def prepare_order_summary(v, ctx):
    """job-prepare-order-summary: applies the customer's choice per producer using the DMN result
    (deliveryOptions[i] belongs to producers[i]); a producer that does not deliver stays on collection."""
    method = v.get("deliveryMethod") or "collection"
    options = v.get("deliveryOptions") or []
    producers, lines, total = [], [], money(0)
    for i, p in enumerate(v.get("producers") or []):
        offered = options[i] if i < len(options) and options[i] else ["collection"]
        if isinstance(offered, str):
            offered = [offered]
        chosen = method if method in offered else offered[0]
        producers.append(dict(p, deliveryMethod=chosen))
        total += money(p["subtotal"])
        lines.append(f'{p["name"]} ({chosen}): ' + ", ".join(f'{i["productName"]} x {i["quantity"]}'
                                                            for i in p["items"]) + f' = {gbp(p["subtotal"])}')
    return {"producers": producers, "orderTotal": to_float(total),
            "orderSummary": "\n".join(lines) + f"\nTotal: {gbp(total)}"}


def reserve_stock(v, ctx):
    """job-reserve-stock: all-or-nothing reservation; STOCK_UNAVAILABLE -> 'Stock changed, re-check'."""
    reservation_id = f"RES-{ctx.process_instance_key}"
    with ctx.store.tx() as tx:
        existing = tx.get("reservations", reservation_id)
        if existing and existing["status"] == "RESERVED":
            return {"reservationId": reservation_id}
        products = {p["productId"]: p for p in tx.all("products")}
        short = [l for l in v.get("basket") or []
                 if int(products.get(l["productId"], {}).get("stock", 0)) < int(l["quantity"])]
        if short:
            raise ProcessError("STOCK_UNAVAILABLE",
                               "Stock changed for " + ", ".join(l.get("productName", l["productId"]) for l in short))
        for line in v["basket"]:
            p = products[line["productId"]]
            p["stock"] = int(p["stock"]) - int(line["quantity"])
            tx.put("products", p["productId"], p)
        tx.put("reservations", reservation_id, {
            "reservationId": reservation_id, "status": "RESERVED", "reservedAt": now_iso(),
            "lines": [{"productId": l["productId"], "quantity": int(l["quantity"])} for l in v["basket"]]})
    return {"reservationId": reservation_id}


def create_order(v, ctx):
    order_id = f"ORD-{ctx.process_instance_key}"
    with ctx.store.tx() as tx:
        if not tx.get("orders", order_id):
            tx.put("orders", order_id, {
                "orderId": order_id, "status": "PENDING_PAYMENT", "createdAt": now_iso(),
                "customerId": v.get("customerId"), "customerEmail": v.get("customerEmail"),
                "deliveryMethod": v.get("deliveryMethod"), "reservationId": v.get("reservationId"),
                "basket": v.get("basket"), "orderTotal": v.get("orderTotal")})
    return {"orderId": order_id}


def split_by_producer(v, ctx):
    """job-split-by-producer: builds producerOrders - the F2 script task reads
    producerOrder.producer and producerOrder.total."""
    order_id = v["orderId"]
    producer_orders = []
    for n, p in enumerate(v.get("producers") or [], start=1):
        producer_orders.append({
            "subOrderId": f"{order_id}-{n:02d}",
            "producer": {"producerId": p["producerId"], "name": p["name"], "email": p["email"]},
            "total": p["subtotal"], "items": p["items"], "deliveryMethod": p.get("deliveryMethod", "collection")})
    with ctx.store.tx() as tx:
        order = tx.get("orders", order_id)
        order["producerOrders"] = producer_orders
        tx.put("orders", order_id, order)
    return {"producerOrders": producer_orders}


HANDOVER = ["orderId", "customerId", "customerName", "customerEmail", "producerOrders", "orderTotal",
            "reservationId", "deliveryMethod"]


def publish_order_ready(v, ctx):
    """Message end event 'Order ready for payment' (job-publish-order-ready, header messageName).
    declineCount/retryCount start at 0 so F2's gateway conditions always compare numbers."""
    payload = {k: v.get(k) for k in HANDOVER if v.get(k) is not None}
    payload.update(declineCount=0, retryCount=0)
    name = ctx.headers.get("messageName", "OrderReadyForPayment")
    ctx.publish(name, v["orderId"], payload, message_id=f"{name}-{v['orderId']}")
    return {}
