"""
Unit tests for the job workers. They need no Camunda cluster: each handler is
called with a FakeJob that behaves like the SDK's ConnectedJobContext.

Run from the repository root:   pytest automation/
"""
import asyncio
import logging
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from camunda_orchestration_sdk import JobError

import catalogue as db
import workers as w

BPMN_DIR = Path(__file__).resolve().parent.parent / "models" / "camunda" / "bpmn"
VALID_EXPIRY = "12/30"


class FakeVariables(dict):
    def to_dict(self):
        return dict(self)


class FakeClient:
    def __init__(self):
        self.published = []

    async def publish_message(self, data):
        self.published.append(data)


class FakeJob:
    def __init__(self, variables, instance_key=1001, headers=None):
        self.variables = FakeVariables(variables)
        self.process_instance_key = instance_key
        self.element_id = "test-element"
        self.custom_headers = headers or {}
        self.log = logging.getLogger("fake-job")
        self.client = FakeClient()


def run(handler, variables, **kwargs):
    return asyncio.run(handler(FakeJob(variables, **kwargs)))


def dmn_delivery_options(producers):
    """Same rules as models/camunda/dmn/delivery-options-table.dmn (COLLECT hit policy)."""
    return [["collection"] + (["delivery"] if p["offersDelivery"] else []) for p in producers]


def f2_settlements(producer_orders):
    """Same calculation as F2's 'Calculate Producer Amounts and Commission' script task."""
    return [{"producer": po["producer"], "total": po["total"],
             "commission": po["total"] * 0.05, "producerAmount": po["total"] * 0.95}
            for po in producer_orders]


@pytest.fixture(autouse=True)
def fresh_store():
    db.reset()


# ---------- model <-> code consistency ----------

def test_every_bpmn_job_type_has_a_worker_and_vice_versa():
    ns = {"zeebe": "http://camunda.org/schema/zeebe/1.0"}
    job_types = {td.get("type")
                 for f in BPMN_DIR.rglob("*.bpmn")
                 for td in ET.parse(f).getroot().iterfind(".//zeebe:taskDefinition", ns)}
    assert job_types == set(w.WORKERS)


# ---------- authentication ----------

def test_login_with_test_account():
    out = run(w.check_credentials, {"email": "Test@Example.com ", "password": "Password1"})
    assert out["credentialsValid"] is True and out["customerId"] == "CUST-0001"
    assert out["password"] is None


def test_three_failed_logins_reach_the_gateway_threshold():
    v = {"email": "test@example.com", "password": "wrong"}
    for _ in range(3):
        v |= run(w.check_credentials, v)
        v["password"] = "wrong"
    assert v["credentialsValid"] is False and v["loginAttempts"] >= 3  # =loginAttempts >= 3


def test_signup_then_login_and_duplicate_rejected():
    out = run(w.create_account, {"fname": "Ann", "lname": "Lee", "email": "ann@x.test", "password": "Secret!23"})
    assert out["loggedIn"] and out["password"] is None
    assert run(w.check_credentials, {"email": "ann@x.test", "password": "Secret!23"})["credentialsValid"]
    with pytest.raises(JobError) as err:
        run(w.create_account, {"fname": "Eve", "lname": "X", "email": "ann@x.test", "password": "other"})
    assert err.value.error_code == "AUTH_FAILED"


# ---------- F1 ----------

def checkout(basket, delivery="delivery", instance_key=1001):
    """Runs the F1 service tasks in model order and returns the process variables."""
    v = {"basket": basket, "customerId": "CUST-0001", "customerEmail": "test@example.com"}
    v |= run(w.check_stock, v)
    assert v["stockStatus"] == "ALL_AVAILABLE"
    v |= run(w.identify_producers, v)
    v["deliveryOptions"] = dmn_delivery_options(v["producers"])
    v["deliveryChoice"] = delivery
    v |= run(w.prepare_order_summary, v)
    v |= run(w.reserve_stock, v, instance_key=instance_key)
    v |= run(w.create_order, v, instance_key=instance_key)
    v |= run(w.split_by_producer, v)
    return v


def test_multi_vendor_checkout_builds_producer_orders():
    v = checkout([{"productId": "carrots", "quantity": 2}, {"productId": "cheddar", "quantity": 1}])
    # Valley Organics delivers (300 + 350 fee); Mendip Dairy is collection only (450)
    assert [(po["producer"]["name"], po["deliveryMethod"], po["total"]) for po in v["producerOrders"]] == [
        ("Valley Organics", "delivery", 650), ("Mendip Dairy", "collection", 450)]
    assert v["totalAmount"] == 1100
    assert db.PRODUCTS["carrots"]["stock"] == 8
    assert v["orderId"] == "ORD-1001" and "Total to pay: £11.00" in v["orderSummary"]


def test_single_product_form_without_output_mapping():
    out = run(w.check_stock, {"productId": "milk", "quantity": 3})
    assert out["basket"] == [{"productId": "milk", "quantity": 3}] and out["stockStatus"] == "ALL_AVAILABLE"


def test_empty_basket():
    assert run(w.check_stock, {})["stockStatus"] == "EMPTY"


def test_partial_stock_then_continue_ends_the_loop():
    v = {"basket": [{"productId": "eggs", "quantity": 3}, {"productId": "milk", "quantity": 1}]}
    v |= run(w.check_stock, v)
    assert v["stockStatus"] == "PARTIAL"
    v |= run(w.show_unavailable_items, v)
    assert "you asked for 3, 1 available" in v["unavailableMessage"]
    v["basketDecision"] = "continue"
    v |= run(w.check_stock, v)
    assert v["stockStatus"] == "ALL_AVAILABLE" and v["basket"][0] == {"productId": "eggs", "quantity": 1}


def test_out_of_stock_item_removed_leaves_empty_basket():
    db.PRODUCTS["eggs"]["stock"] = 0
    v = {"basket": [{"productId": "eggs", "quantity": 1}]}
    v |= run(w.check_stock, v)
    v |= run(w.show_unavailable_items, v)
    v["basketDecision"] = "continue"
    assert run(w.check_stock, v)["stockStatus"] == "EMPTY"


def test_stock_changed_raises_stock_unavailable():
    v = {"basket": [{"productId": "eggs", "quantity": 1}]}
    run(w.reserve_stock, v, instance_key=1)
    with pytest.raises(JobError) as err:
        run(w.reserve_stock, v, instance_key=2)
    assert err.value.error_code == "STOCK_UNAVAILABLE"


def test_reserve_and_create_order_are_idempotent():
    v = {"basket": [{"productId": "milk", "quantity": 2}]}
    assert run(w.reserve_stock, v)["reservationId"] == run(w.reserve_stock, v)["reservationId"]
    assert db.PRODUCTS["milk"]["stock"] == 18


def test_publish_order_ready_message():
    job = FakeJob({"orderId": "ORD-1", "producerOrders": [], "totalAmount": 500},
                  headers={"messageName": "OrderReadyForPayment"})
    asyncio.run(w.publish_order_ready(job))
    message = job.client.published[0]
    assert message.name == "OrderReadyForPayment" and message.correlation_key == "ORD-1"
    assert message.variables.to_dict()["declineCount"] == 0


# ---------- F2 ----------

def pay(card, order_id="ORD-1", **extra):
    v = {"orderId": order_id, "cardNumber": card, "cardExpiryDate": VALID_EXPIRY,
         "cardCvvCode": "123", "totalAmount": 1100, **extra}
    return run(w.submit_payment, v)


def test_approved_payment_clears_card_fields():
    out = pay("4242 4242 4242 4242")
    assert out["paymentStatus"] == "APPROVED"
    assert all(out[f] is None for f in w.CARD_FIELDS)
    assert "4242424242424242" not in str(db.PAYMENTS) + str(db.AUDIT)


def test_three_declines_reach_release_stock():
    v = {"declineCount": 0}
    for _ in range(3):
        v |= pay("4000000000000002", declineCount=v["declineCount"])
    assert v["paymentStatus"] == "DECLINED" and v["declineCount"] == 3  # =declineCount >= 3


def test_insufficient_funds_card_approves_on_retry():
    assert pay("4000000000009995")["paymentStatus"] == "DECLINED"
    assert pay("4000000000009995", declineCount=1)["paymentStatus"] == "APPROVED"


def test_outage_raises_bpmn_error_then_recovers():
    for _ in range(2):
        with pytest.raises(JobError) as err:
            pay("4000000000000119")
        assert err.value.error_code == "PAYMENT_SERVICE_UNAVAILABLE"
    assert pay("4000000000000119")["paymentStatus"] == "APPROVED"


@pytest.mark.parametrize("card,expiry,cvv", [
    ("1234", VALID_EXPIRY, "123"), ("4242424242424241", VALID_EXPIRY, "123"),
    ("4242424242424242", "01/20", "123"), ("4242424242424242", VALID_EXPIRY, "1")])
def test_invalid_card_details_are_declined(card, expiry, cvv):
    out = run(w.submit_payment, {"orderId": "ORD-9", "cardNumber": card,
                                 "cardExpiryDate": expiry, "cardCvvCode": cvv})
    assert out["paymentStatus"] == "DECLINED"


def test_approved_order_is_never_charged_twice():
    first = pay("4242424242424242")
    assert pay("4242424242424242")["transactionId"] == first["transactionId"]


def test_release_stock_restores_stock_and_records_reason():
    v = checkout([{"productId": "cheddar", "quantity": 2}])
    assert db.PRODUCTS["cheddar"]["stock"] == 3
    out = run(w.release_stock, {**v, "paymentDecision": "cancel"})
    assert out["failureReason"] == "CUSTOMER_CANCELLED" and db.PRODUCTS["cheddar"]["stock"] == 5
    assert db.ORDERS[v["orderId"]]["status"] == "PAYMENT_FAILED"


def test_successful_order_end_to_end_commission_and_notifications():
    v = checkout([{"productId": "carrots", "quantity": 2}, {"productId": "cheddar", "quantity": 1}])
    v |= pay("4242424242424242", order_id=v["orderId"])
    v["producerSettlements"] = f2_settlements(v["producerOrders"])
    run(w.update_inventory, v)
    run(w.confirm_order, v)
    for settlement in v["producerSettlements"]:
        run(w.notify_producers, {**v, "settlement": settlement})
    out = run(w.record_commission, v)
    # 5% of 650p = 32.5 -> 33p; 5% of 450p = 22.5 -> 23p
    assert out["totalCommission"] == 56
    assert sorted(e["commission"] for e in db.COMMISSION_LEDGER.values()) == [23, 33]
    assert all(e["commission"] + e["producerAmount"] == e["orderValue"] for e in db.COMMISSION_LEDGER.values())
    assert db.ORDERS[v["orderId"]]["status"] == "CONFIRMED"
    assert db.RESERVATIONS[v["reservationId"]]["status"] == "COMMITTED"
    assert sum(e["event"] == "PRODUCER_NOTIFIED" for e in db.AUDIT) == 2