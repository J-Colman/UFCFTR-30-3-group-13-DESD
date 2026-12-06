"""Automatic customer: clicks through Tasklist for you (via the REST API) so you can watch a whole order
run in Operate and in the main.py terminal. Run main.py first, then in a second terminal:

    python simulate_customer.py happy          Alice buys from 3 producers and pays
    python simulate_customer.py guest          guest signs up, then orders
    python simulate_customer.py unavailable    out-of-stock item -> Amend Basket
    python simulate_customer.py stockchange    stock sold out during reservation -> re-check
    python simulate_customer.py declined       3 declined cards -> stock released
    python simulate_customer.py outage         payment service down -> retries -> new card
    python simulate_customer.py login          guest logs in at the second attempt
    python simulate_customer.py signupfix      sign-up with a used email is rejected, then succeeds
    python simulate_customer.py all            every scenario, with a PASS/FAIL summary
"""
from __future__ import annotations

import sys
import time

from marketplace.camunda import Camunda

APPROVE = {"cardholderName": "Alice Smith", "cardNumber": "4242 4242 4242 4242", "cardExpiryDate": "12/28", "cardCvvCode": "123"}
DECLINE = {**APPROVE, "cardNumber": "4000 0000 0000 0002"}
DOWN = {**APPROVE, "cardNumber": "4000 0000 0000 0119"}
c = Camunda()


def wait_task(process_instance: str | None, element: str, process_id: str | None = None, order_id: str | None = None,
              timeout: float = 90) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        filt = {"state": "CREATED", "elementId": element}
        if process_instance:
            filt["processInstanceKey"] = process_instance
        for t in c.search("user-tasks", filt, limit=50):
            if t["userTaskKey"] in USED or (process_id and t.get("processDefinitionId") != process_id):
                continue
            if order_id and c.instance_variables(t["processInstanceKey"]).get("orderId") != order_id:
                continue
            return t
        time.sleep(1)
    raise TimeoutError(f"no task '{element}' appeared")


USED: set = set()   # Tasklist search can lag a moment behind completions


def do(task: dict, variables: dict) -> None:
    USED.add(task["userTaskKey"])
    c._call("POST", f"/user-tasks/{task['userTaskKey']}/completion", json={"variables": variables})
    shown = {k: ("***" if k in ("password", "cardNumber", "cardCvvCode") else v) for k, v in variables.items()}
    print(f"   customer: {task.get('name'):<24} {shown}")


def wait_end(pik: str, timeout: float = 60) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        pi = c.search("process-instances", {"processInstanceKey": pik}, limit=1)
        if pi and pi[0]["state"] != "ACTIVE":
            return pi[0]
        time.sleep(1)
    raise TimeoutError("instance still active")


def child_auth(f1: str) -> str:
    for _ in range(60):
        kids = c.search("process-instances", {"parentProcessInstanceKey": f1, "state": "ACTIVE"}, limit=5)
        if kids:
            return kids[0]["processInstanceKey"]
        time.sleep(1)
    raise TimeoutError("auth not started")


def checkout(who: str, items: list[tuple[str, int]]) -> str:
    f1 = c.start_process("process-f1-checkout", {"sessionEmail": who})["processInstanceKey"]
    print(f"F1 started #{f1} as {who}")
    for i, (pid, qty) in enumerate(items):
        do(wait_task(f1, "browse-products"), {"categoryFilter": "All", "searchText": ""})
        do(wait_task(f1, "add-to-basket"), {"items": [{"productId": pid, "quantity": qty}],
                                            "nextStep": "checkout" if i == len(items) - 1 else "shop"})
    do(wait_task(f1, "proceed-to-checkout"), {})
    return f1


def deliver_and_review(f1: str, choice: str = "collection", simulate: bool = False) -> None:
    do(wait_task(f1, "choose-delivery-option"), {"deliveryChoice": choice})
    do(wait_task(f1, "review-order"), {"reviewDecision": "confirm", "simulateStockChange": simulate})


def pay(f1: str, cards: list[dict], decisions: list[str] = ()) -> dict:
    end_f1 = wait_end(f1)
    order_id = c.instance_variables(f1).get("orderId")
    print(f"   F1 {end_f1['state']} -> order {order_id} handed to F2")
    t = wait_task(None, "enter-payment-details", "process-f2-payment", order_id)
    f2 = t["processInstanceKey"]
    do(t, cards[0])
    for i, d in enumerate(decisions):
        do(wait_task(f2, "retry-or-cancel", timeout=120), {"paymentDecision": d})
        if d == "retry":
            do(wait_task(f2, "enter-payment-details"), cards[min(i + 1, len(cards) - 1)])
    for _ in range(150):
        tasks = [t for t in c.search("user-tasks", {"processInstanceKey": f2, "state": "CREATED"}, limit=5)
                 if t["elementId"] in ("order-confirmation", "order-not-completed") and t["userTaskKey"] not in USED]
        if tasks:
            do(tasks[0], {"rating": "Excellent"} if tasks[0]["elementId"] == "order-confirmation" else {})
            break
        time.sleep(1)
    wait_end(f2, 120)
    return c.instance_variables(f2)


def happy():
    f1 = c.start_process("process-f1-checkout", {"sessionEmail": "alice@example.com"})["processInstanceKey"]
    print(f"F1 started #{f1} as alice (two products in one Add to basket, then carrots again)")
    do(wait_task(f1, "browse-products"), {"categoryFilter": "All"})
    do(wait_task(f1, "add-to-basket"), {"items": [{"productId": "carrots", "quantity": 1},
                                                  {"productId": "sourdough", "quantity": 1}], "nextStep": "shop"})
    do(wait_task(f1, "browse-products"), {})
    do(wait_task(f1, "add-to-basket"), {"items": [{"productId": "carrots", "quantity": 1},
                                                  {"productId": "honey", "quantity": 1}], "nextStep": "checkout"})
    do(wait_task(f1, "proceed-to-checkout"), {})
    deliver_and_review(f1, "collection")
    v = pay(f1, [APPROVE])
    carrots = [l for l in v["order"]["lines"] if l["productId"] == "carrots"]
    return v["order"]["status"] == "CONFIRMED" and len(v["producerSettlements"]) == 3 and carrots[0]["quantity"] == 2


def guest():
    f1 = checkout("guest", [("eggs", 1), ("jam", 2)])
    a = child_auth(f1)
    do(wait_task(a, "login-or-signup"), {"accountChoice": "new"})
    do(wait_task(a, "signup"), {"fname": "Carol", "lname": "White", "email": f"carol{int(time.time())}@example.com",
                                 "password": "Secret1234", "postcode": "BS7 8CC"})
    deliver_and_review(f1, "delivery")
    v = pay(f1, [APPROVE])
    return v["order"]["status"] == "CONFIRMED" and v["customer"]["firstName"] == "Carol"


def unavailable():
    f1 = checkout("bob@example.com", [("squash", 1), ("cheddar", 1)])
    do(wait_task(f1, "amend-basket"), {"basketDecision": "continue"})
    deliver_and_review(f1, "collection")
    v = pay(f1, [APPROVE])
    return v["order"]["status"] == "CONFIRMED" and len(v["order"]["lines"]) == 1


def stockchange():
    f1 = checkout("alice@example.com", [("milk", 1), ("cheddar", 1)])
    deliver_and_review(f1, "collection", simulate=True)
    do(wait_task(f1, "amend-basket"), {"basketDecision": "continue"})
    deliver_and_review(f1, "collection")
    v = pay(f1, [APPROVE])
    return v["order"]["status"] == "CONFIRMED" and len(v["order"]["lines"]) == 1


def declined():
    f1 = checkout("alice@example.com", [("eggs", 2)])
    deliver_and_review(f1)
    v = pay(f1, [DECLINE], ["retry", "retry"])
    return v["order"]["status"] == "PAYMENT_FAILED" and v["declineCount"] == 3


def outage():
    f1 = checkout("bob@example.com", [("jam", 1)])
    deliver_and_review(f1)
    print("   (payment service down: 3 automatic retries, 10 s apart)")
    v = pay(f1, [DOWN, APPROVE], ["retry"])
    return v["order"]["status"] == "CONFIRMED"


def login():
    f1 = checkout("guest", [("cheddar", 1)])
    a = child_auth(f1)
    do(wait_task(a, "login-or-signup"), {"accountChoice": "existing"})
    do(wait_task(a, "login"), {"email": "bob@example.com", "password": "wrong-password"})
    do(wait_task(a, "login"), {"email": "bob@example.com", "password": "Password123!"})
    deliver_and_review(f1, "collection")
    v = pay(f1, [APPROVE])
    return v["order"]["status"] == "CONFIRMED" and v["customer"]["customerId"] == "C002"


def signupfix():
    f1 = checkout("guest", [("jam", 1)])
    a = child_auth(f1)
    do(wait_task(a, "login-or-signup"), {"accountChoice": "new"})
    do(wait_task(a, "signup"), {"fname": "Al", "lname": "Smith", "email": "alice@example.com", "password": "Secret1234"})
    do(wait_task(a, "signup"), {"fname": "Dan", "lname": "Green", "email": f"dan{int(time.time())}@example.com",
                                "password": "Secret1234"})
    deliver_and_review(f1, "delivery")
    v = pay(f1, [APPROVE])
    return v["order"]["status"] == "CONFIRMED" and v["customer"]["firstName"] == "Dan"


SCENARIOS = {"happy": happy, "guest": guest, "unavailable": unavailable, "stockchange": stockchange,
             "declined": declined, "outage": outage, "login": login, "signupfix": signupfix}

if __name__ == "__main__":
    names = list(SCENARIOS) if sys.argv[1:] == ["all"] else (sys.argv[1:] or ["happy"])
    results = {}
    for n in names:
        print(f"\n=== {n} ===")
        try:
            results[n] = SCENARIOS[n]()
        except Exception as exc:
            print("   ERROR", exc)
            results[n] = False
    print("\n" + "\n".join(f"{'PASS' if ok else 'FAIL'}  {n}" for n, ok in results.items()))
    sys.exit(0 if all(results.values()) else 1)
