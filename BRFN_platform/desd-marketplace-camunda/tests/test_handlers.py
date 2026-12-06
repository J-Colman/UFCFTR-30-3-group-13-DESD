"""End-to-end scenarios: handlers called in the order the token moves through the group's
models, with the FEEL script task and DMN reproduced in Python."""
import pytest

from marketplace import auth_handlers as auth
from marketplace import checkout_handlers as f1
from marketplace import payment_handlers as f2
from marketplace.common import ProcessError

from dmn_eval import evaluate

CARD = {"cardholderName": "Alice Smith", "cardExpiryDate": "12/30", "cardCvvCode": "123"}


def run(handler, v, ctx):
    v.update(handler(dict(v), ctx) or {})
    return v


def stock(store, pid):
    with store.tx() as tx:
        return tx.get("products", pid)["stock"]


def f1_to_message(v, ctx, method="delivery"):
    run(f1.check_stock, v, ctx)
    assert v["stockStatus"] == "ALL_AVAILABLE"
    run(f1.identify_producers, v, ctx)
    v["deliveryOptions"] = [evaluate(p) for p in v["producers"]]       # DMN multi-instance
    v["deliveryMethod"] = method                                       # form-choose-delivery-option
    run(f1.prepare_order_summary, v, ctx)
    v["reviewDecision"] = "confirm"
    for h in (f1.reserve_stock, f1.create_order, f1.split_by_producer):
        run(h, v, ctx)
    ctx.outbound.clear()
    f1.publish_order_ready(v, ctx)
    msg = ctx.outbound[0]
    assert msg.name == "OrderReadyForPayment" and msg.correlation_key == v["orderId"]
    p = dict(msg.variables)
    # FEEL script task 'Calculate Producer Amounts and Commission' (multi-instance)
    p["producerSettlements"] = [{"producer": o["producer"], "total": o["total"],
                                 "commission": o["total"] * 0.05, "producerAmount": o["total"] * 0.95}
                                for o in p["producerOrders"]]
    return p


def test_happy_path(store, ctx_factory):
    ctx = ctx_factory()
    v = {"loggedIn": True, "customerId": "C001", "customerEmail": "alice@example.com",
         "basket": [{"productId": "PR001", "quantity": 2}, {"productId": "PR007", "quantity": 1},
                    {"productId": "PR001", "quantity": 1}]}
    p = f1_to_message(v, ctx, method="delivery")
    assert v["basket"][0]["quantity"] == 3
    methods = {x["name"]: x["deliveryMethod"] for x in v["producers"]}
    assert methods == {"Green Acre Farm": "delivery", "Bristol Bee Co.": "collection"}  # Bee Co. cannot deliver
    assert p["declineCount"] == 0 and p["orderTotal"] == pytest.approx(3 * 2.40 + 7.20)
    assert stock(store, "PR001") == 37

    c2 = ctx_factory(pik=2)
    p.update(CARD, cardNumber="4242 4242 4242 4242")
    run(f2.submit_payment, p, c2)
    assert p["paymentStatus"] == "APPROVED" and p["cardNumber"] is None
    for h in (f2.update_inventory, f2.confirm_order, f2.record_commission):
        run(h, p, c2)
    for s in p["producerSettlements"]:
        f2.notify_producers(dict(p, settlement=s), c2)
    with store.tx() as tx:
        assert tx.get("orders", p["orderId"])["status"] == "CONFIRMED"
        assert len(tx.all("commission_ledger")) == 2
    assert p["commissionTotal"] == pytest.approx((7.20 + 7.20) * 0.05)
    assert len(store.query("SELECT * FROM outbox")) == 3


def test_unavailable_items_continue_with_updated_basket(store, ctx_factory):
    ctx = ctx_factory()
    v = {"basket": [{"productId": "PR003", "quantity": 1}, {"productId": "PR007", "quantity": 5},
                    {"productId": "PR002", "quantity": 1}]}
    run(f1.check_stock, v, ctx)
    assert v["stockStatus"] == "PARTIAL"
    run(f1.show_unavailable_items, v, ctx)
    v["basketDecision"] = "continue"                                   # form-amend-basket
    run(f1.check_stock, v, ctx)
    assert v["stockStatus"] == "ALL_AVAILABLE"
    assert {l["productId"]: l["quantity"] for l in v["basket"]} == {"PR007": 3, "PR002": 1}


def test_review_amend_keeps_basket(store, ctx_factory):
    ctx = ctx_factory()
    v = {"basket": [{"productId": "PR001", "quantity": 1}], "basketDecision": "continue"}
    run(f1.check_stock, v, ctx)
    assert v["basket"][0]["quantity"] == 1 and v["stockStatus"] == "ALL_AVAILABLE"


def test_empty_basket(store, ctx_factory):
    ctx = ctx_factory()
    v = {"basket": [{"productId": "PR003", "quantity": 1}]}
    run(f1.check_stock, v, ctx)
    run(f1.show_unavailable_items, v, ctx)
    v["basketDecision"] = "continue"
    run(f1.check_stock, v, ctx)
    assert v["stockStatus"] == "EMPTY"
    assert run(f1.check_stock, {"basket": []}, ctx)["stockStatus"] == "EMPTY"


def test_stock_changed_at_reservation(store, ctx_factory):
    ctx = ctx_factory()
    v = {"basket": [{"productId": "PR007", "quantity": 3}]}
    run(f1.check_stock, v, ctx)
    with store.tx() as tx:
        p = tx.get("products", "PR007")
        p["stock"] = 1
        tx.put("products", "PR007", p)
    with pytest.raises(ProcessError) as err:
        f1.reserve_stock(v, ctx)
    assert err.value.code == "STOCK_UNAVAILABLE" and stock(store, "PR007") == 1


def test_login_signup_and_lockout(store, ctx_factory):
    ctx = ctx_factory()
    ok = auth.check_credentials({"email": "alice@example.com", "password": "Password123!"}, ctx)
    assert ok["loggedIn"] is True and ok["password"] is None
    v = {}
    for _ in range(3):
        v.update(email="alice@example.com", password="nope")
        run(auth.check_credentials, v, ctx)
    assert v["loggedIn"] is False and v["loginAttempts"] == 3     # -> error end AUTH_FAILED
    new = auth.create_account({"fname": "Cara", "lname": "Lee", "email": "cara@example.com",
                               "password": "Str0ng!pass"}, ctx)
    assert new["loggedIn"] and new["customerName"] == "Cara Lee"
    again = auth.check_credentials({"email": "cara@example.com", "password": "Str0ng!pass"}, ctx)
    assert again["loggedIn"]
    dup = auth.create_account({"fname": "x", "lname": "y", "email": "cara@example.com", "password": "a"}, ctx)
    assert dup["loggedIn"] is False


def _order(store, ctx_factory):
    v = {"customerEmail": "bob@example.com", "basket": [{"productId": "PR002", "quantity": 2}]}
    p = f1_to_message(v, ctx_factory(pik=50))
    return p, ctx_factory(pik=51)


def test_three_declines_then_release(store, ctx_factory):
    p, ctx = _order(store, ctx_factory)
    p.update(CARD, cardNumber="4000000000000002")
    for _ in range(3):
        run(f2.submit_payment, p, ctx)           # Retry? -> same card (form has no card fields)
    assert p["paymentStatus"] == "DECLINED" and p["declineCount"] >= 3
    run(f2.release_stock, p, ctx)
    assert p["failureReason"] == "TOO_MANY_DECLINES" and p["cardNumber"] is None
    assert stock(store, "PR002") == 12


def test_decline_then_retry_succeeds(store, ctx_factory):
    p, ctx = _order(store, ctx_factory)
    p.update(CARD, cardNumber="4000 0000 0000 9995")
    run(f2.submit_payment, p, ctx)
    assert p["paymentStatus"] == "DECLINED" and "Insufficient" in p["paymentFailureReason"]
    p["paymentDecision"] = "retry"
    run(f2.submit_payment, p, ctx)
    assert p["paymentStatus"] == "APPROVED"


def test_service_outage_then_recovery(store, ctx_factory):
    p, ctx = _order(store, ctx_factory)
    p.update(CARD, cardNumber="4000 0000 0000 0119")
    for retry in (1, 2):
        with pytest.raises(ProcessError) as err:
            f2.submit_payment(p, ctx)
        assert err.value.code == "PAYMENT_SERVICE_UNAVAILABLE"
        assert not retry > 3                     # 'Retries left?' -> Wait 1 min
    run(f2.submit_payment, p, ctx)
    assert p["paymentStatus"] == "APPROVED"


def test_customer_cancels(store, ctx_factory):
    p, ctx = _order(store, ctx_factory)
    p["paymentDecision"] = "cancel"
    run(f2.release_stock, p, ctx)
    assert p["failureReason"] == "CUSTOMER_CANCELLED" and stock(store, "PR002") == 12


def test_dmn():
    assert evaluate({"offersDelivery": True}) == ["collection", "delivery"]
    assert evaluate({"offersDelivery": False}) == ["collection"]
