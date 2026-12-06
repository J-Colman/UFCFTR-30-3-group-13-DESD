
```python

"""Unit tests for the job handlers - no Camunda needed:  python -m pytest -q

They call each handler with the variables Camunda would send and check the variables it returns,
using a temporary copy of the marketplace data so data/store.json is never touched.
An end-to-end check against a running Camunda is:  python simulate_customer.py all
"""
import json
import shutil

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from marketplace import handlers as h
from marketplace import store

JOB = {"processInstanceKey": "2251799813685001", "customHeaders": {}}


@pytest.fixture(autouse=True)
def temp_store(tmp_path, monkeypatch):
    seed = tmp_path / "seed.json"
    shutil.copy(store.SEED, seed)
    monkeypatch.setattr(store, "SEED", seed)
    monkeypatch.setattr(store, "STORE", tmp_path / "store.json")
    store.reset()
    yield


def stock(pid):
    return store.products()[pid]["stock"]


def test_every_job_type_in_the_models_has_a_handler():
    import pathlib, re
    root = pathlib.Path(__file__).resolve().parent.parent
    models = next((d for d in (root / "models" / "bpmn", root.parent / "models" / "camunda" / "bpmn") if d.is_dir()))
    types = set()
    for f in list(models.glob("operational-*.bpmn")) + list(models.glob("sub-processes/*.bpmn")):
        types |= set(re.findall(r'taskDefinition type="([^"]+)"', f.read_text()))
    assert types and types <= set(h.JOBS), types - set(h.JOBS)


def test_load_catalogue_logs_in_demo_customer_and_lists_all_products():
    out = h.load_catalogue({"sessionEmail": "alice@example.com"}, JOB)
    assert out["loggedIn"] is True and out["customer"]["customerId"] == "C001"
    assert len(out["catalogue"]) == len(out["productOptions"]) == 8
    assert out["customerLabel"] == "Alice Smith"


def test_load_catalogue_merges_duplicate_basket_lines():
    out = h.load_catalogue({"visitStarted": True, "basket": [{"productId": "eggs", "quantity": 1},
                                                             {"productId": "eggs", "quantity": 2}]}, JOB)
    assert out["basket"] == [{"productId": "eggs", "quantity": 3}]


@pytest.mark.parametrize("basket,status", [([], "EMPTY"), ([{"productId": "eggs", "quantity": 1}], "OK"),
                                           ([{"productId": "squash", "quantity": 1}], "PARTIAL")])
def test_check_stock_status(basket, status):
    assert h.check_stock({"basket": basket}, JOB)["stockStatus"] == status


def test_show_unavailable_caps_and_removes():
    out = h.show_unavailable_items({"basket": [{"productId": "honey", "quantity": 5},
                                               {"productId": "squash", "quantity": 1}]}, JOB)
    assert out["basket"] == [{"productId": "honey", "quantity": 3}]
    assert "Wildflower honey" in out["unavailableMessage"] and "squash" in out["unavailableMessage"]


def test_identify_producers_feeds_the_dmn():
    out = h.identify_producers({"basket": [{"productId": "sourdough", "quantity": 1},
                                           {"productId": "honey", "quantity": 1}]}, JOB)
    by_id = {p["producerId"]: p for p in out["producers"]}
    assert by_id["P03"]["offersDelivery"] is False and by_id["P04"]["offersDelivery"] is True


def test_reserve_then_release_restores_stock():
    v = {"basket": [{"productId": "eggs", "quantity": 2}]}
    h.reserve_stock(v, JOB)
    assert stock("eggs") == 10
    h.release_stock({"order": {"checkoutInstance": JOB["processInstanceKey"], "orderId": "ORD-1"}}, JOB)
    assert stock("eggs") == 12


def test_reserve_stock_raises_bpmn_error_when_sold_out():
    with pytest.raises(h.BpmnError) as err:
        h.reserve_stock({"basket": [{"productId": "eggs", "quantity": 1}], "simulateStockChange": True}, JOB)
    assert err.value.code == "STOCK_UNAVAILABLE"


def test_split_by_producer_totals():
    v = {"orderId": "ORD-1", "order": {"lines": [{"productId": "carrots", "quantity": 2},
                                                 {"productId": "cheddar", "quantity": 1}]}}
    out = {p["producerId"]: p["total"] for p in h.split_by_producer(v, JOB)["producerOrders"]}
    assert out == {"P01": 4.8, "P02": 4.5}


@pytest.mark.parametrize("token,status", [("tok_sandbox_approve", "APPROVED"), ("tok_sandbox_decline", "DECLINED")])
def test_submit_payment(token, status):
    out = h.submit_payment({"paymentCard": {"token": token, "last4": "4242"}, "orderTotalLabel": "£1.00"}, JOB)
    assert out["paymentStatus"] == status


def test_submit_payment_outage_is_a_bpmn_error():
    with pytest.raises(h.BpmnError) as err:
        h.submit_payment({"paymentCard": {"token": "tok_sandbox_unavailable"}}, JOB)
    assert err.value.code == "PAYMENT_SERVICE_UNAVAILABLE"


def test_check_credentials():
    ok = h.check_credentials({"email": "Alice@Example.com", "password": "Password123!"}, JOB)
    bad = h.check_credentials({"email": "alice@example.com", "password": "nope", "loginAttempts": 2}, JOB)
    assert ok["credentialsValid"] is True and ok["password"] is None
    assert bad["credentialsValid"] is False and bad["loginAttempts"] == 3


def test_create_account_rejects_duplicates_and_short_passwords():
    good = {"fname": "Carol", "lname": "White", "email": "carol@example.com", "password": "Secret1234"}
    assert h.create_account(good, JOB)["accountCreated"] is True
    assert h.create_account(good, JOB)["accountCreated"] is False
    assert h.create_account({**good, "email": "dan@example.com", "password": "short"}, JOB)["accountCreated"] is False


def test_record_commission_is_five_percent():
    v = {"orderId": "ORD-1", "producerSettlements": [{"producer": "Green Acre Farm", "total": 20.0,
                                                     "commission": 1.0, "producerAmount": 19.0}]}
    out = h.record_commission(v, JOB)
    assert out["commissionTotal"] == 1.0
    assert json.loads(store.STORE.read_text())["ledger"][0]["status"] == "PENDING_WEEKLY_SETTLEMENT"
```