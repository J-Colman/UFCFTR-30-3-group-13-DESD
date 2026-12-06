"""
Integration test for the marketplace job workers (F1 checkout -> F2 payment).

camunda-orchestration-sdk has no in-process test harness yet (the equivalent
of camunda-process-test used by the java/ and nodejs/ examples), so this test
drives the real REST API against a running local cluster.

Requires `c8ctl cluster start` to be running before `pytest` is invoked.
The tests are skipped automatically when no cluster answers on
CAMUNDA_REST_ADDRESS (default http://localhost:8080).

User tasks are completed through the REST API with the same variables the
group's forms submit (nextStep, basketDecision, reviewDecision, ...).
"""

import asyncio
import json
import os
import time

import httpx
import pytest
from camunda_orchestration_sdk import (
    CamundaAsyncClient,
    ProcessCreationById,
    ProcessInstanceSearchQuery,
    UserTaskCompletionRequest,
    UserTaskSearchQuery,
    VariableSearchQuery,
)

try:  # camunda-orchestration-sdk 10.2+
    from camunda_orchestration_sdk import ProcessInstanceCreationInstructionBaseVariables as StartVariables
except ImportError:  # 10.0 / 10.1
    from camunda_orchestration_sdk import ProcessInstanceCreationInstructionByIdVariables as StartVariables

from marketplace.config import resource_files
from workers import STORE, register_workers

REST = os.getenv("CAMUNDA_REST_ADDRESS", "http://localhost:8080/v2")
CONFIG = {
    "CAMUNDA_REST_ADDRESS": REST,
    "CAMUNDA_REST_ADDRESS_EXACT": True,
    "CAMUNDA_AUTH_STRATEGY": os.getenv("CAMUNDA_AUTH_STRATEGY", "NONE"),
}
F1 = "process-f1-checkout"
CARD = {"cardholderName": "Alice Smith", "cardExpiryDate": "12/30", "cardCvvCode": "123"}
TIMEOUT = 90
_COMPLETED: set[str] = set()  # search results lag behind the engine, so never pick a task twice


def _cluster_running() -> bool:
    try:
        return httpx.get(f"{REST}/topology", timeout=3).status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = pytest.mark.skipif(not _cluster_running(), reason="no cluster - run `c8ctl cluster start` first")


# ----------------------------------------------------------------- helpers
async def _poll(fetch, what: str):
    deadline = time.monotonic() + TIMEOUT
    while time.monotonic() < deadline:
        value = await fetch()
        if value:
            return value
        await asyncio.sleep(0.5)
    raise AssertionError(f"timed out waiting for {what}")


async def complete_task(client: CamundaAsyncClient, process_instance_key: str, element_id: str,
                        variables: dict | None = None) -> None:
    """Wait for the user task to appear, then complete it as the form would."""
    async def fetch():
        result = await client.search_user_tasks(data=UserTaskSearchQuery.from_dict({"filter": {
            "processInstanceKey": str(process_instance_key), "elementId": element_id, "state": "CREATED"}}))
        fresh = [t.user_task_key for t in result.items if str(t.user_task_key) not in _COMPLETED]
        return fresh[0] if fresh else None

    key = await _poll(fetch, f"user task '{element_id}'")
    _COMPLETED.add(str(key))
    await client.complete_user_task(key, data=UserTaskCompletionRequest.from_dict({"variables": variables or {}}))


async def child_instance(client: CamundaAsyncClient, parent_key: str) -> str:
    async def fetch():
        result = await client.search_process_instances(data=ProcessInstanceSearchQuery.from_dict(
            {"filter": {"parentProcessInstanceKey": str(parent_key)}}))
        return str(result.items[0].process_instance_key) if result.items else None
    return await _poll(fetch, "Authenticate Customer instance")


async def f2_instance(client: CamundaAsyncClient, f1_key: str) -> str:
    """F2 is started by the OrderReadyForPayment message, so find it by its orderId variable."""
    order_id = json.dumps(f"ORD-{f1_key}")

    async def fetch():
        result = await client.search_variables(data=VariableSearchQuery.from_dict(
            {"filter": {"name": "orderId", "value": order_id}}))
        keys = {str(v.process_instance_key) for v in result.items} - {str(f1_key)}
        return keys.pop() if keys else None
    return await _poll(fetch, "F2 instance")


async def wait_completed(client: CamundaAsyncClient, key: str) -> None:
    async def fetch():
        state = str((await client.get_process_instance(str(key))).state)
        assert "INCIDENT" not in state.upper(), f"instance {key} has an incident"
        return "COMPLETED" in state.upper()
    await _poll(fetch, f"process instance {key} to complete")


async def run_scenario(scenario) -> None:
    STORE.seed(reset=True)
    async with CamundaAsyncClient(configuration=CONFIG) as client:
        await client.deploy_resources_from_files(resource_files())
        register_workers(client)
        worker_task = asyncio.create_task(client.run_workers())
        try:
            await scenario(client)
        finally:
            worker_task.cancel()
            try:
                await worker_task
            except asyncio.CancelledError:
                pass


async def start_f1(client: CamundaAsyncClient, variables: dict) -> str:
    result = await client.create_process_instance(data=ProcessCreationById(
        process_definition_id=F1, variables=StartVariables.from_dict(variables)))
    return str(result.process_instance_key)


def order(key: str) -> dict:
    with STORE.tx() as tx:
        return tx.get("orders", f"ORD-{key}")


def stock(product_id: str) -> int:
    with STORE.tx() as tx:
        return tx.get("products", product_id)["stock"]


# ----------------------------------------------------------------- scenarios
def test_guest_login_checkout_and_payment_complete() -> None:
    """Happy path: guest logs in through the called process, F1 hands over to F2, payment approved."""
    async def scenario(client):
        f1 = await start_f1(client, {"basket": [{"productId": "PR001", "quantity": 2},
                                                {"productId": "PR007", "quantity": 1}], "loggedIn": False})
        await complete_task(client, f1, "browse-products")
        await complete_task(client, f1, "add-to-basket", {"nextStep": "checkout"})
        await complete_task(client, f1, "proceed-to-checkout")
        auth = await child_instance(client, f1)
        await complete_task(client, auth, "login-or-signup", {"accountChoice": "existing"})
        await complete_task(client, auth, "log-in", {"email": "alice@example.com", "password": "Password123!"})
        await complete_task(client, f1, "choose-delivery-option", {"deliveryMethod": "delivery"})
        await complete_task(client, f1, "review-order", {"reviewDecision": "confirm"})
        await wait_completed(client, f1)

        f2 = await f2_instance(client, f1)
        await complete_task(client, f2, "enter_payment_details", dict(CARD, cardNumber="4242 4242 4242 4242"))
        await wait_completed(client, f2)

        assert order(f1)["status"] == "CONFIRMED"
        assert stock("PR001") == 38 and stock("PR007") == 2
        with STORE.tx() as tx:
            assert len(tx.all("commission_ledger")) == 2

    asyncio.run(run_scenario(scenario))


def test_three_declines_release_stock() -> None:
    """Declined card, customer retries twice -> too many declines -> Release Stock -> Payment failed."""
    async def scenario(client):
        f1 = await start_f1(client, {"basket": [{"productId": "PR002", "quantity": 2}], "loggedIn": True,
                                     "customerId": "C001", "customerEmail": "alice@example.com"})
        await complete_task(client, f1, "browse-products")
        await complete_task(client, f1, "add-to-basket", {"nextStep": "checkout"})
        await complete_task(client, f1, "proceed-to-checkout")
        await complete_task(client, f1, "choose-delivery-option", {"deliveryMethod": "collection"})
        await complete_task(client, f1, "review-order", {"reviewDecision": "confirm"})
        await wait_completed(client, f1)
        assert stock("PR002") == 10

        f2 = await f2_instance(client, f1)
        await complete_task(client, f2, "enter_payment_details", dict(CARD, cardNumber="4000 0000 0000 0002"))
        await complete_task(client, f2, "retry_or_cancel", {"paymentDecision": "retry"})
        await complete_task(client, f2, "retry_or_cancel", {"paymentDecision": "retry"})
        await wait_completed(client, f2)

        assert order(f1)["status"] == "PAYMENT_FAILED"
        assert order(f1)["failureReason"] == "TOO_MANY_DECLINES"
        assert stock("PR002") == 12

    asyncio.run(run_scenario(scenario))


def test_unavailable_items_amend_then_cancel_at_review() -> None:
    """Out-of-stock item -> Show Unavailable Items -> 'Continue with updated basket' -> cancel at review."""
    async def scenario(client):
        f1 = await start_f1(client, {"basket": [{"productId": "PR003", "quantity": 1},
                                                {"productId": "PR001", "quantity": 1}], "loggedIn": True,
                                     "customerId": "C001"})
        await complete_task(client, f1, "browse-products")
        await complete_task(client, f1, "add-to-basket", {"nextStep": "checkout"})
        await complete_task(client, f1, "proceed-to-checkout")
        await complete_task(client, f1, "amend-basket", {"basketDecision": "continue"})
        await complete_task(client, f1, "choose-delivery-option", {"deliveryMethod": "collection"})
        await complete_task(client, f1, "review-order", {"reviewDecision": "cancel"})
        await wait_completed(client, f1)
        assert order(f1) is None

    asyncio.run(run_scenario(scenario))


@pytest.mark.skipif(os.getenv("RUN_SLOW") != "1", reason="waits for two 1-minute retry timers; set RUN_SLOW=1")
def test_payment_service_down_then_recovers() -> None:
    """Card ...0119: two outages -> Service down -> Count Retry -> Wait 1 min (x2) -> approved."""
    async def scenario(client):
        f1 = await start_f1(client, {"basket": [{"productId": "PR004", "quantity": 1}], "loggedIn": True,
                                     "customerId": "C001", "customerEmail": "alice@example.com"})
        await complete_task(client, f1, "browse-products")
        await complete_task(client, f1, "add-to-basket", {"nextStep": "checkout"})
        await complete_task(client, f1, "proceed-to-checkout")
        await complete_task(client, f1, "choose-delivery-option", {"deliveryMethod": "delivery"})
        await complete_task(client, f1, "review-order", {"reviewDecision": "confirm"})
        await wait_completed(client, f1)
        f2 = await f2_instance(client, f1)
        await complete_task(client, f2, "enter_payment_details", dict(CARD, cardNumber="4000 0000 0000 0119"))
        global TIMEOUT
        TIMEOUT = 200
        await wait_completed(client, f2)
        assert order(f1)["status"] == "CONFIRMED"

    asyncio.run(run_scenario(scenario))
