"""Shared types and helpers for all job handlers.

Handlers are plain Python functions ``handler(variables: dict, ctx: JobContext) -> dict``.
They know nothing about Zeebe, so they can be unit-tested without a running engine.
``marketplace.worker`` adapts them to pyzeebe job workers.
"""
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

PENNY = Decimal("0.01")


class ProcessError(Exception):
    """A business error that the BPMN model catches with an error boundary/end event.

    The ``code`` must match an ``errorCode`` defined in the .bpmn file.
    """

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code
        self.message = message or code


@dataclass
class OutboundMessage:
    name: str
    correlation_key: str
    variables: dict
    message_id: str
    ttl_ms: int = 3_600_000


@dataclass
class JobContext:
    store: Any
    process_instance_key: int = 0
    bpmn_process_id: str = ""
    element_id: str = ""
    job_type: str = ""
    headers: dict = field(default_factory=dict)
    outbound: list = field(default_factory=list)

    def publish(self, name, correlation_key, variables, message_id):
        """Queue a Zeebe message. The worker publishes it before completing the job."""
        self.outbound.append(OutboundMessage(name, str(correlation_key), variables, message_id))


def money(value) -> Decimal:
    if value is None:
        return Decimal("0.00")
    return Decimal(str(value)).quantize(PENNY, rounding=ROUND_HALF_UP)


def to_float(value: Decimal) -> float:
    """Zeebe variables are JSON, so money leaves Python as a 2-dp float."""
    return float(money(value))


def gbp(value) -> str:
    return f"£{money(value):,.2f}"
