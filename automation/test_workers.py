"""
Unit tests for the job workers. They dont need a Camunda cluster: each handler is
called with a FakeJob that behaves like the SDK's ConnectedJobContext, and each
test gets its own fresh SQLite database.

Run from the repository root:   python -m pytest automation/
"""
import asyncio
import json
import logging
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path

import pytest
from camunda_orchestration_sdk import JobError

import store
import workers as w

MODELS_DIR = Path(__file__).resolve().parent.parent / "models" / "camunda"
BPMN_DIR = MODELS_DIR / "bpmn"
FORMS_DIR = MODELS_DIR / "forms"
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
    return [["collection"] + (["delivery"] if p["offersDelivery"] else []) for p in producers]


def f2_settlements(producer_orders):
    return [{"producer": po["producer"], "total": po["total"],
             "commission": po["total"] * 0.05, "producerAmount": po["total"] * 0.95}
            for po in producer_orders]


def stock(product_id):
    return store.get_product(product_id)["stock"]


def form_by_id(form_id):
    for path in FORMS_DIR.glob("*.form"):
        form = json.loads(path.read_text(encoding="utf-8"))
        if form.get("id") == form_id:
            return form
    pytest.fail(f"No form with id {form_id} in {FORMS_DIR}")


def field(form, key):
    stack = list(form.get("components", []))
    while stack:
        component = stack.pop()
        if component.get("key") == key:
            return component
        stack.extend(component.get("components", []))
    pytest.fail(f'Form {form.get("id")} has no field with key {key}')


@pytest.fixture(autouse=True)
def fresh_store(tmp_path, monkeypatch):
    monkeypatch.setenv("BRFN_DB_PATH", str(tmp_path / "test.db"))
    store.reset()


def test_every_bpmn_job_type_has_a_worker_and_vice_versa():
    ns = {"zeebe": "http://camunda.org/schema/zeebe/1.0"}
    job_types = {td.get("type")
                 for f in BPMN_DIR.rglob("*.bpmn")
                 for td in ET.parse(f).getroot().iterfind(".//zeebe:taskDefinition", ns)}
    assert job_types == set(w.WORKERS)


def _components(form):
    stack = list(form.get("components", []))
    while stack:
        component = stack.pop()
        yield component
        stack.extend(component.get("components", []))


def test_browse_form_is_the_one_page_shop():
    """Browse Products must have a dynamic list over catalogueItems (a quantity to add per
    product) and one over basketItems (quantity and a remove checkbox per basket line), plus
    the nextStep choice used by the Keep Shopping? gateway. Neither list may let the customer
    add or delete rows: the worker matches rows to products by position."""
    form = form_by_id("form-browse-products")
    lists = {c.get("path"): c for c in _components(form) if c.get("type") == "dynamiclist"}
    assert set(lists) == {"catalogueItems", "basketItems"}
    assert not any(l.get("allowAddRemove") for l in lists.values())
    catalogue_fields = {c.get("key"): c for c in _components(lists["catalogueItems"])}
    assert catalogue_fields["quantity"]["type"] == "number"
    basket_fields = {c.get("key"): c for c in _components(lists["basketItems"])}
    assert basket_fields["quantity"]["type"] == "number" and basket_fields["remove"]["type"] == "checkbox"
    assert field(form, "categoryFilter")["valuesKey"] == "categoryOptions"
    assert {v["value"] for v in field(form, "nextStep")["values"]} == {"shop", "checkout"}


def test_catalogue_matches_the_case_study():
    products = store.list_products()
    producers = {p["producerId"]: store.get_producer(p["producerId"]) for p in products}
    assert len(products) >= 30 and len(producers) >= 8
    assert {p["category"] for p in products} == set(store.CATEGORY_ORDER)
    assert all(pr["milesFromCentre"] <= 20 for pr in producers.values())  # 20-mile radius
    assert all(p["bestBefore"] and p["harvestDate"] and p["storage"] for p in products)


def test_load_catalogue_rows_show_live_data_and_the_basket_as_its_own_list():
    out = run(w.load_catalogue, {"basket": [{"productId": "carrots", "quantity": 4}]})
    rows = dict(zip(out["catalogueOrder"], out["catalogueItems"]))
    assert len(rows) == len(store.list_products())
    assert rows["carrots"]["quantity"] == 0 and rows["carrots"]["available"] == 10  # catalogue only adds
    assert out["basketOrder"] == ["carrots"] and out["basketItems"][0]["productId"] == "carrots"
    assert out["basketItems"][0]["quantity"] == 4 and out["basketItems"][0]["remove"] is False
    assert out["basketItems"][0]["unitPrice"] == store.get_product("carrots")["unitPrice"]
    assert out["basketPrices"] == [r["unitPrice"] for r in out["basketItems"]]
    assert out["basketTotal"].startswith("Goods total")
    assert "Valley Organics, Chew Magna (8 miles)" in rows["carrots"]["display"]
    assert rows["strawberries"]["available"] == 0 and "not in season yet" in rows["strawberries"]["display"]
    assert rows["piccalilli"]["available"] == 0 and "Sold out" in rows["piccalilli"]["display"]
    assert "available" not in rows["carrots"]["display"]  # the form shows live stock instead
    assert rows["carrots"]["productCategory"] == "Vegetables"
    assert {r["productCategory"] for r in rows.values()} == set(store.CATEGORY_ORDER)
    assert out["categoryOptions"][0] == {"label": "All categories", "value": "all"}
    assert [o["value"] for o in out["categoryOptions"][1:]] == store.CATEGORY_ORDER
    assert out["categoryFilter"] == "all"
    assert out["productIndex"] == [{"display": r["display"], "productCategory": r["productCategory"]}
                                   for r in out["catalogueItems"]]
    assert "Allergens: milk" in rows["cheddar"]["display"]
    assert "Organic Carrots 1kg x4" in out["basketSummary"]
    empty = run(w.load_catalogue, {})
    assert empty["basketSummary"] is None and empty["basketItems"] == []  # nothing chosen yet
    assert empty["basketTotal"] == "Your basket is empty."


def test_past_best_before_product_cannot_be_chosen():
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    with store.transaction() as conn:
        conn.execute("UPDATE products SET best_before = ? WHERE product_id = 'milk'", (yesterday,))
    out = run(w.load_catalogue, {})
    row = out["catalogueItems"][out["catalogueOrder"].index("milk")]
    assert row["available"] == 0 and "past its best-before date" in row["display"]


def test_basket_built_from_the_shop_page_quantities():
    page = run(w.load_catalogue, {})
    # What Camunda sends back: one {quantity} per row, in the same order, no product ids
    submitted = [{"quantity": 0} for _ in page["catalogueOrder"]]
    submitted[page["catalogueOrder"].index("carrots")] = {"quantity": 2}
    submitted[page["catalogueOrder"].index("honey")] = {"quantity": 1}
    out = run(w.update_basket_summary, {"catalogueItems": submitted, "catalogueOrder": page["catalogueOrder"]})
    assert sorted(out["basket"], key=lambda line: line["productId"]) == [
        {"productId": "carrots", "quantity": 2}, {"productId": "honey", "quantity": 1}]
    assert "Stoke Gifford Hives" in out["basketSummary"]


def test_basket_from_a_filtered_shop_page():
    page = run(w.load_catalogue, {})
    order = page["catalogueOrder"]
    dairy = [pid for pid, r in zip(order, page["catalogueItems"]) if r["productCategory"] == "Dairy"]
    # What Camunda sent in incident 2251799873021025: hidden rows cleared, visible rows shifted
    submitted = [None] * 4 + [{"quantity": 0} for _ in dairy]
    submitted[4 + dairy.index("cheddar")] = {"quantity": 2}
    v = {"catalogueItems": submitted, "catalogueOrder": order, "productIndex": page["productIndex"],
         "categoryFilter": "Dairy", "searchText": None}
    assert run(w.update_basket_summary, v)["basket"] == [{"productId": "cheddar", "quantity": 2}]
    # Search works the same way, and keeps the existing basket
    v |= {"categoryFilter": "all", "searchText": "HONEY",  # shows honeycomb, then honey
          "catalogueItems": [None, {"quantity": 0}, {"quantity": 1}],
          "basketItems": [{"quantity": 1, "remove": False}], "basketOrder": ["kale"]}
    assert sorted(run(w.update_basket_summary, v)["basket"], key=lambda l: l["productId"]) == [
        {"productId": "honey", "quantity": 1}, {"productId": "kale", "quantity": 1}]


def test_filtered_shop_page_with_a_row_count_mismatch_raises():
    page = run(w.load_catalogue, {})
    v = {"catalogueItems": [{"quantity": 1}], "catalogueOrder": page["catalogueOrder"],
         "productIndex": page["productIndex"], "categoryFilter": "Dairy"}
    with pytest.raises(ValueError, match="products were visible"):
        run(w.update_basket_summary, v)


def test_payment_form_accepts_a_three_digit_cvv():
    rules = field(form_by_id("form-enter-payment-details"), "cardCvvCode").get("validate", {})
    assert int(rules.get("minLength", 0)) <= 3 <= int(rules.get("maxLength", 99))


# Authentication

def test_login_with_test_account():
    out = run(w.check_credentials, {"email": "Test@Example.com ", "password": "Password1"})
    assert out["credentialsValid"] is True and out["customerId"] == "CUST-0001"
    assert out["password"] is None


def test_three_failed_logins_reach_the_gateway_threshold():
    v = {"email": "test@example.com", "password": "wrong"}
    for _ in range(3):
        v |= run(w.check_credentials, v)
        v["password"] = "wrong"
    assert v["credentialsValid"] is False and v["loginAttempts"] >= 3  # = loginAttempts >= 3


def test_signup_then_login_and_duplicate_rejected():
    out = run(w.create_account, {"fname": "Ann", "lname": "Lee", "email": "ann@x.test", "password": "Secret!23"})
    assert out["loggedIn"] and out["password"] is None
    assert run(w.check_credentials, {"email": "ann@x.test", "password": "Secret!23"})["credentialsValid"]
    with pytest.raises(JobError) as err:
        run(w.create_account, {"fname": "Eve", "lname": "X", "email": "ann@x.test", "password": "other"})
    assert err.value.error_code == "AUTH_FAILED"


def test_passwords_are_stored_hashed():
    run(w.create_account, {"fname": "Ann", "lname": "Lee", "email": "ann@x.test", "password": "Secret!23"})
    raw = store._read("SELECT * FROM accounts WHERE email = 'ann@x.test'")[0]
    assert "Secret!23" not in json.dumps(dict(raw))


# F1

def checkout(basket, delivery="delivery", instance_key=1001, address=None):
    """Runs the F1 service tasks in model order and returns the process variables."""
    v = {"basket": basket, "customerId": "CUST-0001", "customerEmail": "test@example.com"}
    if address is not None:
        v["deliveryAddress"] = address  # Choose Delivery Option only submits it for delivery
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
    assert stock("carrots") == 8
    assert v["orderId"] == "ORD-1001" and "Total to pay: £11.00" in v["orderSummary"]
    assert "contains: milk" in v["orderSummary"]
    assert "Mendip Dairy**: Mature Cheddar 250g x1 at £4.50 each = £4.50 (collection only)" in v["basketSummary"]
    assert "delivery (+£3.50) or collection" in v["basketSummary"]


def test_delivery_address_shown_on_review_and_recorded_with_the_order():
    v = checkout([{"productId": "carrots", "quantity": 1}], address=" 12 Park Row\n\nBristol BS1 5LJ ")
    assert "**Deliver to:** 12 Park Row, Bristol BS1 5LJ" in v["orderSummary"]
    assert any(e["event"] == "DELIVERY_ADDRESS" and e["detail"] == "12 Park Row, Bristol BS1 5LJ"
               for e in store.audit_trail(v["orderId"]))


def test_no_address_on_a_collection_order_even_if_one_was_typed_earlier():
    # Mendip Dairy is collection only, and an address left over from an earlier pass is ignored
    v = checkout([{"productId": "cheddar", "quantity": 1}], delivery="collection",
                 instance_key=1002, address="12 Park Row")
    assert "Deliver to" not in v["orderSummary"]
    assert not any(e["event"] == "DELIVERY_ADDRESS" for e in store.audit_trail(v["orderId"]))


def test_order_revision_increases_with_each_change():
    v = checkout([{"productId": "milk", "quantity": 1}])
    assert v["orderRevision"] == 2  # created r1, split r2
    v |= run(w.submit_payment, {**v, "cardNumber": "4242424242424242",
                                "cardExpiryDate": VALID_EXPIRY, "cardCvvCode": "123"})
    assert v["orderRevision"] == 3 and store.get_order(v["orderId"])["status"] == "PAID"
    revisions = [e["order_revision"] for e in store.audit_trail(v["orderId"]) if e["order_revision"]]
    assert revisions == sorted(revisions)


def test_repeated_basket_lines_are_merged():
    out = run(w.update_basket_summary, {"basket": [{"productId": "carrots", "quantity": 2},
                                                   {"productId": "carrots", "quantity": 1},
                                                   {"productId": "cheddar", "quantity": 1}]})
    assert out["basket"] == [{"productId": "carrots", "quantity": 3}, {"productId": "cheddar", "quantity": 1}]
    assert "Organic Carrots 1kg x3 at £1.50 each" in out["basketSummary"]
    assert "Goods total: £9.00" in out["basketSummary"]
    assert run(w.update_basket_summary, {})["basketSummary"] == "Your basket is empty."


def test_keep_browsing_round_trip_keeps_the_basket():
    basket = [{"productId": "carrots", "quantity": 2}, {"productId": "honey", "quantity": 1}]
    page = run(w.load_catalogue, {"basket": basket})
    out = run(w.update_basket_summary, submit_unchanged(page))
    assert sorted(out["basket"], key=lambda line: line["productId"]) == basket


def submit_unchanged(page, **changes):
    """What Browse Products submits: only each row's input fields, plus the order lists."""
    return {"catalogueItems": [{"quantity": r["quantity"]} for r in page["catalogueItems"]],
            "catalogueOrder": page["catalogueOrder"],
            "basketItems": [{"quantity": r["quantity"], "remove": r["remove"]} for r in page["basketItems"]],
            "basketOrder": page["basketOrder"], **changes}


def test_basket_list_edits_removes_and_catalogue_adds():
    page = run(w.load_catalogue, {"basket": [{"productId": "carrots", "quantity": 2},
                                             {"productId": "honey", "quantity": 1}]})
    v = submit_unchanged(page)
    v["basketItems"][page["basketOrder"].index("carrots")]["quantity"] = 5       # edit
    v["basketItems"][page["basketOrder"].index("honey")]["remove"] = True        # remove
    v["catalogueItems"][page["catalogueOrder"].index("carrots")]["quantity"] = 1  # add more
    v["catalogueItems"][page["catalogueOrder"].index("cheddar")]["quantity"] = 2  # add new
    out = run(w.update_basket_summary, v)
    assert sorted(out["basket"], key=lambda l: l["productId"]) == [
        {"productId": "carrots", "quantity": 6}, {"productId": "cheddar", "quantity": 2}]
    v = submit_unchanged(page)
    v["basketItems"][page["basketOrder"].index("honey")]["quantity"] = 0         # 0 also removes
    assert run(w.update_basket_summary, v)["basket"] == [{"productId": "carrots", "quantity": 2}]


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


def test_product_past_best_before_counts_as_unavailable():
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    with store.transaction() as conn:
        conn.execute("UPDATE products SET best_before = ? WHERE product_id = 'milk'", (yesterday,))
    v = {"basket": [{"productId": "milk", "quantity": 1}]}
    v |= run(w.check_stock, v)
    assert v["stockStatus"] == "PARTIAL"
    assert "past its best-before date" in run(w.show_unavailable_items, v)["unavailableMessage"]


def test_out_of_stock_item_removed_leaves_empty_basket():
    store.set_stock("eggs", 0)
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
    assert stock("milk") == 18
    first = run(w.create_order, {"totalAmount": 240})
    assert run(w.create_order, {"totalAmount": 240})["orderRevision"] == first["orderRevision"]


def test_data_survives_a_worker_restart():
    checkout([{"productId": "cheddar", "quantity": 2}])
    store._initialised_path = None  # what a restart does: the next call reconnects
    assert stock("cheddar") == 3 and store.get_order("ORD-1001")["status"] == "PENDING_PAYMENT"


def test_publish_order_ready_message():
    job = FakeJob({"orderId": "ORD-1", "producerOrders": [], "totalAmount": 500, "orderRevision": 2},
                  headers={"messageName": "OrderReadyForPayment"})
    asyncio.run(w.publish_order_ready(job))
    message = job.client.published[0]
    assert message.name == "OrderReadyForPayment" and message.correlation_key == "ORD-1"
    assert message.variables.to_dict()["declineCount"] == 0


# F2

def pay(card, order_id="ORD-1", **extra):
    v = {"orderId": order_id, "cardNumber": card, "cardExpiryDate": VALID_EXPIRY,
         "cardCvvCode": "123", "totalAmount": 1100, **extra}
    return run(w.submit_payment, v)


def test_approved_payment_clears_card_fields_and_stores_masked_card_only():
    out = pay("4242 4242 4242 4242")
    assert out["paymentStatus"] == "APPROVED"
    assert all(out[f] is None for f in w.CARD_FIELDS)
    everything = json.dumps([dict(r) for t in store.TABLES for r in store._read(f"SELECT * FROM {t}")])
    assert "4242424242424242" not in everything and "**** **** **** 4242" in everything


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


def test_operator_is_alerted_once_when_retries_run_out():
    v = {"orderId": "ORD-1001", "retryCount": 4}
    assert run(w.alert_operator, v) == {"operatorAlerted": True}
    run(w.alert_operator, v)  # a retried job must not queue a second alert
    alerts = [n for n in store.notifications() if n["kind"] == "OPERATOR_ALERT"]
    assert len(alerts) == 1
    assert alerts[0]["recipient"] == w.OPERATOR_EMAIL and "4 attempt(s)" in alerts[0]["body"]
    assert any(e["event"] == "OPERATOR_ALERTED" for e in store.audit_trail("ORD-1001"))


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
    assert stock("cheddar") == 3
    out = run(w.release_stock, {**v, "paymentDecision": "cancel"})
    assert out["failureReason"] == "CUSTOMER_CANCELLED" and stock("cheddar") == 5
    assert store.get_order(v["orderId"])["status"] == "PAYMENT_FAILED"
    assert store.notifications()[-1]["kind"] == "ORDER_NOT_PLACED"


def test_successful_order_end_to_end_commission_and_simulated_notices():
    v = checkout([{"productId": "carrots", "quantity": 2}, {"productId": "cheddar", "quantity": 1}])
    v |= pay("4242424242424242", order_id=v["orderId"])
    v["producerSettlements"] = f2_settlements(v["producerOrders"])
    run(w.update_inventory, v)
    out = run(w.confirm_order, v)
    for settlement in v["producerSettlements"]:
        run(w.notify_producers, {**v, "settlement": settlement})
    commission = run(w.record_commission, v)
    assert commission["totalCommission"] == 56
    entries = store.ledger()
    assert sorted(e["commission"] for e in entries) == [23, 33]
    assert all(e["commission"] + e["producer_amount"] == e["order_value"] for e in entries)
    assert store.get_order(v["orderId"])["status"] == "CONFIRMED"
    assert store.get_reservation(v["reservationId"])["status"] == "COMMITTED"
    assert out["customerNoticeQueued"] is True and "customerNotified" not in out
    notices = store.notifications()
    assert len(notices) == 3 and {n["status"] for n in notices} == {"QUEUED_SIMULATED"}