"""Job workers for the DESD marketplace (camunda-orchestration-sdk, Camunda 8 REST API v2).

Each async handler below is registered for one job type used in bpmn/*.bpmn.
The business logic lives in marketplace/*.py as plain functions, so it can be
unit-tested without a cluster; this module adapts it to the SDK:

* the handler's dict result completes the job with those variables;
* marketplace.common.ProcessError  -> JobError  (BPMN error caught in the model);
* any other exception              -> job failure (Zeebe retries, then an incident in Operate).
"""

import asyncio
import logging
import sys
from pathlib import Path
from typing import Callable

# Ensure marketplace package is importable regardless of current working directory
_here = Path(__file__).resolve().parent
for _candidate in [_here, _here / "desd-marketplace-camunda"]:
    if (_candidate / "marketplace").is_dir() and str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from camunda_orchestration_sdk import (
    CamundaAsyncClient,
    ConnectedJobContext,
    JobError,
    MessagePublicationRequest,
    MessagePublicationRequestVariables,
    WorkerConfig,
)
from camunda_orchestration_sdk.errors import ConflictError

from marketplace import auth_handlers as auth
from marketplace import checkout_handlers as f1
from marketplace import payment_handlers as f2
from marketplace.common import JobContext, ProcessError
from marketplace.config import DB_PATH
from marketplace.store import Store

log = logging.getLogger("marketplace.workers")

STORE = Store(DB_PATH)
STORE.seed()  # first run only; `python cli.py reset-data` restores the sandbox data


def get_vars(job: ConnectedJobContext) -> dict:
    return job.variables.to_dict() if job.variables else {}


def _headers(job: ConnectedJobContext) -> dict:
    headers = getattr(job, "custom_headers", None)
    return headers.to_dict() if hasattr(headers, "to_dict") else {}


async def _run(job: ConnectedJobContext, handler: Callable[[dict, JobContext], dict]) -> dict[str, object]:
    ctx = JobContext(store=STORE, process_instance_key=str(job.process_instance_key),
                     bpmn_process_id=str(job.process_definition_id), element_id=str(job.element_id),
                     job_type=str(job.type_), headers=_headers(job))
    try:
        result = await asyncio.to_thread(handler, get_vars(job), ctx)
    except ProcessError as err:
        await asyncio.to_thread(STORE.audit, ctx, "BPMN_ERROR", f"{err.code}: {err.message}")
        raise JobError(err.code, err.message)
    except Exception as err:
        await asyncio.to_thread(STORE.audit, ctx, "FAILED", repr(err))
        raise

    for msg in ctx.outbound:
        try:
            await job.client.publish_message(data=MessagePublicationRequest(
                name=msg.name, correlation_key=msg.correlation_key, time_to_live=msg.ttl_ms,
                message_id=msg.message_id,
                variables=MessagePublicationRequestVariables.from_dict(msg.variables)))
        except ConflictError:
            log.info("%s already published (idempotent retry)", msg.message_id)

    await asyncio.to_thread(STORE.audit, ctx, "COMPLETED", ",".join(sorted((result or {}).keys())))
    return result or {}


# Authenticate Customer Sub-Process (bpmn/auth-customer.bpmn)

async def check_credentials(job: ConnectedJobContext) -> dict[str, object]:
    return await _run(job, auth.check_credentials)


async def create_account(job: ConnectedJobContext) -> dict[str, object]:
    return await _run(job, auth.create_account)


# F1: Stock and Producers (bpmn/f1-checkout.bpmn)
# 'Determine Delivery Options' is a business rule task: the engine evaluates
# dmn/delivery-options.dmn itself, so it needs no job worker.

async def check_stock(job: ConnectedJobContext) -> dict[str, object]:
    return await _run(job, f1.check_stock)


async def show_unavailable_items(job: ConnectedJobContext) -> dict[str, object]:
    return await _run(job, f1.show_unavailable_items)


async def identify_producers(job: ConnectedJobContext) -> dict[str, object]:
    return await _run(job, f1.identify_producers)


async def prepare_order_summary(job: ConnectedJobContext) -> dict[str, object]:
    return await _run(job, f1.prepare_order_summary)


async def reserve_stock(job: ConnectedJobContext) -> dict[str, object]:
    return await _run(job, f1.reserve_stock)


async def create_order(job: ConnectedJobContext) -> dict[str, object]:
    return await _run(job, f1.create_order)


async def split_by_producer(job: ConnectedJobContext) -> dict[str, object]:
    return await _run(job, f1.split_by_producer)


async def publish_order_ready(job: ConnectedJobContext) -> dict[str, object]:
    """Message end event: publishes OrderReadyForPayment (correlation key orderId), which starts F2."""
    return await _run(job, f1.publish_order_ready)


# F2: Payment, Commission and Producer Notification (bpmn/f2-payment.bpmn)
# 'Calculate Producer Amounts and Commission', 'Count Retry' and
# 'Set Unavailable Message' are FEEL script tasks evaluated by the engine.

async def submit_payment(job: ConnectedJobContext) -> dict[str, object]:
    return await _run(job, f2.submit_payment)


async def release_stock(job: ConnectedJobContext) -> dict[str, object]:
    return await _run(job, f2.release_stock)


async def update_inventory(job: ConnectedJobContext) -> dict[str, object]:
    return await _run(job, f2.update_inventory)


async def confirm_order(job: ConnectedJobContext) -> dict[str, object]:
    return await _run(job, f2.confirm_order)


async def notify_producers(job: ConnectedJobContext) -> dict[str, object]:
    return await _run(job, f2.notify_producers)


async def record_commission(job: ConnectedJobContext) -> dict[str, object]:
    return await _run(job, f2.record_commission)


WORKERS = {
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
    "submit-payment": submit_payment,
    "release-stock": release_stock,
    "update-inventory": update_inventory,
    "confirm-order": confirm_order,
    "notify-producers": notify_producers,
    "record-commission": record_commission,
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
