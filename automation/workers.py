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
    password = v.get("password")


async def create_account(job: ConnectedJobContext) -> dict[str, object]:
    return {}


# F1: Stock and Producers

async def check_stock(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def show_unavailable_items(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def identify_producers(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def determine_delivery_options(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def prepare_order_summary(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def reserve_stock(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def create_order(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def split_by_producer(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def publish_order_ready(job: ConnectedJobContext) -> dict[str, object]:
    return {}

# F2: Payment, Commission and Producer Notification

async def submit_payment(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def release_stock(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def update_inventory(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def confirm_order(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def notify_producers(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def record_commission(job: ConnectedJobContext) -> dict[str, object]:
    v = get_vars(job)
    #settlements = v.get("producerSettlements") or []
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
