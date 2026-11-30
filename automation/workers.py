import asyncio
import uuid

from camunda_orchestration_sdk import (
    CamundaAsyncClient,
    ConnectedJobContext,
    MessagePublicationRequest,
    MessagePublicationRequestVariables,
    WorkerConfig,
)

ACCOUNTS = {
    "test@example.com": {
        "password": "Password1",
        "customerId": "cust-test0001"
    }
}

def get_vars(job: ConnectedJobContext) -> dict:
    return job.variables.to_dict()


# Authenticate Customer Sub-Process

async def check_credentials(job: ConnectedJobContext) -> dict[str, object]:
    v = get_vars(job)
    email = str(v.get("email") or "").strip().lower()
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
    }


async def create_account(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info(f"Processing cratng-account job: {job.job_key}")

    fname = job.variables.to_dict().get("fname")
    lname = job.variables.to_dict().get("lname")
    email = job.variables.to_dict().get("email")
    password = job.variables.to_dict().get("pass")

    job.log.info(f"variables for creating an account = {fname,lname,email, password}")
    job.log.info(f"account created: {job.job_key}")
    return {}


# F1: Stock and Producers

async def check_stock(job: ConnectedJobContext) -> dict[str, object]:
    job.log.info(f"Processing check-inventory job: {job.job_key}")
    item = job.variables.to_dict().get("item") or "default-item"
    job.log.info(f"Checking inventory for item: {item}")
    # Simulate checking inventory
    await asyncio.sleep(2)
    job.log.info(f"check-inventory job completed: {job.job_key}")
    return {"item": f"{item} allocated"}


async def show_unavailable_items(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def identify_producers(job: ConnectedJobContext) -> dict[str, object]:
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


async def prepare_order_summary(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def reserve_stock(job: ConnectedJobContext) -> dict[str, object]:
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


async def split_by_producer(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def publish_order_ready(job: ConnectedJobContext) -> dict[str, object]:
    return {}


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
}


def register_workers(client: CamundaAsyncClient) -> None:
    for job_type, callback in WORKERS.items():
        client.create_job_worker(
            config=WorkerConfig(
                job_type=job_type,
                job_timeout_milliseconds=10_000,
                max_concurrent_jobs=5,
                worker_name=f"{job_type}-worker",
            ),
            callback=callback,
        )
