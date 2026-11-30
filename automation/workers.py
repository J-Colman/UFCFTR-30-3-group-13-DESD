import asyncio
import uuid

from camunda_orchestration_sdk import (
    CamundaAsyncClient,
    ConnectedJobContext,
    MessagePublicationRequest,
    MessagePublicationRequestVariables,
    WorkerConfig,
    JobError
)


def get_vars(job: ConnectedJobContext) -> dict:
    return job.variables.to_dict()


# Authenticate Customer Sub-Process

async def check_credentials(job: ConnectedJobContext) -> dict[str, object]:
    return {}

async def create_account(job: ConnectedJobContext) -> dict[str, object]:
    return {}


# F1: Stock and Producers

async def check_stock(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def show_unavailable_items(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def identify_producers(job: ConnectedJobContext) -> dict[str, object]:
    # Feeds the multi-instance DMN decision table
    producers = [
        {"name": "Valley Organics", "offersDelivery": True},
        {"name": "Mendip Dairy", "offersDelivery": False},
    ]
    return {"producers": producers}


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
    vars_in = job.variables.to_dict()
    order_id = vars_in.get("orderId")
    if not order_id:
        order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"

    # Extract all variables F2 needs to execute
    payload = {
        "orderId": order_id,
        "customerId": vars_in.get("customerId", "CUST-1001"),
        "producerOrders": vars_in.get("producerOrders", []),
        "reservationId": vars_in.get("reservationId", f"RES-{order_id}"),
        "deliveryChoice": vars_in.get("deliveryChoice", "delivery"),
        "totalAmount": vars_in.get("totalAmount", 0),
    }

    # Publish message to trigger F2 message start event
    await job.client.publish_message(
        data=MessagePublicationRequest(
            name="OrderReadyForPayment",
            correlation_key=order_id,
            message_id=f"OrderReadyForPayment:{order_id}",
            time_to_live=60_000,
            variables=MessagePublicationRequestVariables.from_dict(payload),
        )
    )
    job.log.info(f"Published OrderReadyForPayment for {order_id}")
    return {"orderPublished": True, "orderId": order_id}

async def submit_payment(job: ConnectedJobContext) -> dict[str, object]:
    vars_in = job.variables.to_dict()
    card_number = str(vars_in.get("cardNumber", "")).replace(" ", "")
    decline_count = int(vars_in.get("declineCount", 0))

    # Scenario A: Payment Gateway Outage (Triggers BPMN Error Boundary Event)
    # Lab Task 08 reference: raise JobError
    if card_number.endswith("0119") or vars_in.get("simulateOutage"):
        job.log.warning("Payment service simulated downtime")
        raise JobError(
            error_code="PAYMENT_SERVICE_UNAVAILABLE",
            message="Sandbox payment gateway timeout / 503 Service Unavailable"
        )

    # Scenario B: Card Declined
    if card_number.endswith("0002") or vars_in.get("simulateDecline"):
        decline_count += 1
        job.log.info(f"Payment declined. Decline count: {decline_count}")
        return {
            "paymentStatus": "DECLINED",
            "declineCount": decline_count,
            "paymentFailureReason": "Insufficient funds or card declined by issuer."
        }

    # Scenario C: Approved (Happy Path)
    job.log.info("Payment approved successfully.")
    return {
        "paymentStatus": "APPROVED",
        "declineCount": decline_count,
        "transactionId": f"TXN-{uuid.uuid4().hex[:10].upper()}"
    }

WORKERS = {
    # F1 & Auth
    job-check-credentials": check_credentials,
    "job-create-account": create_account,
    "job-check-stock": check_stock,
    "job-show-unavailable-items": show_unavailable_items,
    "job-identify-producers": identify_producers,
    "job-prepare-order-summary": prepare_order_summary,
    "job-reserve-stock": reserve_stock,
    "job-create-order": create_order,
    "job-split-by-producer": split_by_producer,
    "job-publish-order-ready": publish_order_ready,

    # F2 Workers (Notice the BPMN does not use the "job-" prefix here)
    "submit-payment": submit_payment,
    "update-inventory": update_inventory,
    "confirm-order": confirm_order,
    "notify-producers": notify_producers,
    "record-commission": record_commission,
    "release-stock": release_stock,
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
