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
    return job.variables.to_dict()=


# Authenticate customer sub process

async def check_credentials(job: ConnectedJobContext) -> dict[str, object]:
    vars_in = job.variables.to_dict()
    email = vars_in.get("email", "")
    password = vars_in.get("password", "")
    attempts = int(vars_in.get("loginAttempts", 0))

    job.log.info(f"Authenticating user: {email} (Attempt {attempts + 1})")

    # simulate login logic
    if password == "wrongpass":
        attempts += 1
        if attempts >= 3:
            raise JobError(error_code="AUTH_FAILED", message="Too many failed login attempts.")
        return {
            "credentialsValid": False,
            "loginAttempts": attempts,
            "loggedIn": False,
        }

    return {
        "credentialsValid": True,
        "loginAttempts": attempts,
        "customerId": f"CUST-{uuid.uuid4().hex[:6].upper()}",
        "loggedIn": True,
    }

async def create_account(job: ConnectedJobContext) -> dict[str, object]:
    vars_in = job.variables.to_dict()
    email = vars_in.get("email", "customer@brfn.local")
    customer_id = f"CUST-{uuid.uuid4().hex[:6].upper()}"
    job.log.info(f"Account created for {email} -> {customer_id}")
    return {
        "customerId": customer_id,
        "loggedIn": True,
    }


# F1: Stock and Producers

async def check_stock(job: ConnectedJobContext) -> dict[str, object]:
    vars_in = job.variables.to_dict()
    # mock basket with items from 2 different vendors
    basket = vars_in.get("basketItems") or [
        {"name": "Organic Carrots", "producer": "Valley Organics", "quantity": 2, "unitPrice": 150},
        {"name": "Cheddar Cheese", "producer": "Mendip Dairy", "quantity": 1, "unitPrice": 450},
    ]
    
    # Check for simulated stock states
    stock_status = vars_in.get("simulateStockStatus", "ALL_AVAILABLE")
    if stock_status == "PARTIAL":
        return {
            "stockStatus": "PARTIAL",
            "unavailableItems": ["Organic Carrots (Only 1 in stock)"],
            "basketItems": basket
        }
    elif stock_status == "EMPTY":
        return {
            "stockStatus": "EMPTY",
            "unavailableItems": ["All items currently out of season"],
            "basketItems": []
        }

    return {
        "stockStatus": "ALL_AVAILABLE",
        "unavailableItems": [],
        "basketItems": basket
    }


async def show_unavailable_items(job: ConnectedJobContext) -> dict[str, object]:
    vars_in = job.variables.to_dict()
    job.log.info(f"Displaying unavailable items: {vars_in.get('unavailableItems')}")
    return {}


async def identify_producers(job: ConnectedJobContext) -> dict[str, object]:
    # Feeds data into the multi-instance DMN decision table
    producers = [
        {"name": "Valley Organics", "offersDelivery": True},
        {"name": "Mendip Dairy", "offersDelivery": False},
    ]
    return {"producers": producers}


async def determine_delivery_options(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def prepare_order_summary(job: ConnectedJobContext) -> dict[str, object]:
    vars_in = job.variables.to_dict()
    basket = vars_in.get("basketItems", [])
    delivery = vars_in.get("deliveryChoice", "collection")
    
    subtotal = sum(item.get("quantity", 1) * item.get("unitPrice", 0) for item in basket)
    delivery_fee = 350 if delivery == "delivery" else 0
    total = subtotal + delivery_fee

    summary = f"Order Subtotal: £{subtotal/100:.2f} | Fulfilment ({delivery}): £{delivery_fee/100:.2f} | Total: £{total/100:.2f}"
    job.log.info(f"Order summary prepared: {summary}")
    
    return {
        "orderSummary": summary,
        "totalAmount": total,
    }


async def reserve_stock(job: ConnectedJobContext) -> dict[str, object]:
    return {}


async def create_order(job: ConnectedJobContext) -> dict[str, object]:
    order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"
    job.log.info(f"Master marketplace order created: {order_id}")
    return {"orderId": order_id}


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
        "declineCount": 0,
        "retryCount": 0,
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
    raw_card = str(vars_in.get("cardNumber", "")).replace(" ", "").strip()
    decline_count = int(vars_in.get("declineCount", 0) or 0)
    job.log.info(f"Processing payment: Card ending in ...{raw_card[-4:] if len(raw_card) >= 4 else raw_card}")

    # Scenario A: Payment gateway outage (Triggers BPMN error boundary event) (card ending in 0119)
    if raw_card.endswith("0119") or vars_in.get("simulateOutage") is True:
        job.log.warning("Payment service simulated downtime (card ending in 0119)")
        raise JobError(
            error_code="PAYMENT_SERVICE_UNAVAILABLE",
            message="Sandbox payment gateway timeout / Service Unavailable"
        )

    # Scenario B: Card declined (card ending in 0002)
    if raw_card.endswith("0002") or vars_in.get("simulateDecline") is True:
        decline_count += 1
        job.log.info(f"Payment declined. Decline count: {decline_count}")
        return {
            "paymentStatus": "DECLINED",
            "declineCount": decline_count,
            "paymentFailureReason": "Insufficient funds or card declined by issuer."
        }

    # Scenario C: Approved (happy path (card ending in 4242))
    txn_id = f"TXN-{uuid.uuid4().hex[:10].upper()}"
    job.log.info(f"Payment approved successfully: {txn_id}")
    return {
        "paymentStatus": "APPROVED",
        "declineCount": decline_count,
        "transactionId": txn_id
    }

# F2 Workers

async def update_inventory(job: ConnectedJobContext) -> dict[str, object]:
    vars_in = job.variables.to_dict()
    job.log.info(f"Inventory committed permanently for reservation {vars_in.get('reservationId')}")
    return {"inventoryUpdated": True}

async def confirm_order(job: ConnectedJobContext) -> dict[str, object]:
    vars_in = job.variables.to_dict()
    job.log.info(f"Confirmation email dispatched to customer {vars_in.get('customerId')} for order {vars_in.get('orderId')}")
    return {"customerNotified": True}

async def notify_producers(job: ConnectedJobContext) -> dict[str, object]:
    vars_in = job.variables.to_dict()
    settlement = vars_in.get("settlement", {})
    producer = settlement.get("producer", "Producer")
    amount = settlement.get("producerAmount", 0)
    job.log.info(f"Dispatched order notification to [{producer}]. Payable share: £{amount/100:.2f}")
    return {"producerNotified": True}

async def release_stock(job: ConnectedJobContext) -> dict[str, object]:
    vars_in = job.variables.to_dict()
    res_id = vars_in.get("reservationId")
    job.log.warning(f"Order cancelled or failed. Releasing inventory reservation {res_id} back to stock.")
    return {"stockReleased": True}

async def record_commission(job: ConnectedJobContext) -> dict[str, object]:
    vars_in = job.variables.to_dict()
    settlements = vars_in.get("producerSettlements", [])
    total_commission = sum(s.get("commission", 0) for s in settlements)
    job.log.info(f"Platform commission recorded: £{total_commission/100:.2f} for order {vars_in.get('orderId')}")
    return {"totalCommission": total_commission, "commissionRecorded": True}

WORKERS = {
    # F1 & Auth
    "job-check-credentials": check_credentials,
    "job-create-account": create_account,
    "job-check-stock": check_stock,
    "job-show-unavailable-items": show_unavailable_items,
    "job-identify-producers": identify_producers,
    "job-prepare-order-summary": prepare_order_summary,
    "job-reserve-stock": reserve_stock,
    "job-create-order": create_order,
    "job-split-by-producer": split_by_producer,
    "job-publish-order-ready": publish_order_ready,

    # F2 Workers 
    "submit-payment": submit_payment,
    "job-submit-payment": submit_payment,
    "update-inventory": update_inventory,
    "job-update-inventory": update_inventory,
    "confirm-order": confirm_order,
    "job-confirm-order": confirm_order,
    "notify-producers": notify_producers,
    "job-notify-producers": notify_producers,
    "record-commission": record_commission,
    "job-record-commission": record_commission,
    "release-stock": release_stock,
    "job-release-stock": release_stock,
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
