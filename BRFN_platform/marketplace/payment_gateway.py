"""Sandbox Payment Service (the external "Payment Service" pool in F2).

Behaves like a real card gateway closely enough to exercise every path in the model:

* idempotent per order - a second call for an order that was already approved
  returns the original approval and never charges twice;
* Luhn and expiry validation;
* test cards (same numbers as common provider sandboxes):
    4242 4242 4242 4242  approved
    4000 0000 0000 0002  declined (card declined)
    4000 0000 0000 9995  declined (insufficient funds) on the first attempt, approved on retry
    4000 0000 0000 0119  service outage on the first two calls, then approved
* PAYMENT_SANDBOX_OUTAGE=1 makes every call fail with an outage.

Only the masked card number and last four digits are ever stored.
Swap this class for a real provider client (Stripe, Adyen, ...) in Task 2.
"""
import os
import uuid
from dataclasses import dataclass
from datetime import date

from .store import now_iso


class PaymentServiceUnavailable(Exception):
    pass


@dataclass
class PaymentResult:
    approved: bool
    reference: str
    reason: str
    masked_card: str


DECLINES = {"0002": "Card declined by issuer", "9995": "Insufficient funds"}


def luhn_ok(number: str) -> bool:
    digits = [int(d) for d in number][::-1]
    total = 0
    for i, d in enumerate(digits):
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def mask(number: str) -> str:
    return f"**** **** **** {number[-4:]}" if len(number) >= 4 else "****"


def expiry_ok(expiry: str, today=None) -> bool:
    try:
        mm, yy = expiry.split("/")
        month, year = int(mm), 2000 + int(yy)
    except (ValueError, AttributeError):
        return False
    today = today or date.today()
    return 1 <= month <= 12 and (year, month) >= (today.year, today.month)


class SandboxPaymentGateway:
    def __init__(self, store):
        self.store = store

    def _declined_before(self, order_id):
        with self.store.tx() as tx:
            record = tx.get("payments", order_id, {"attempts": []})
        return any(not a["approved"] for a in record["attempts"])

    def charge(self, order_id, amount, cardholder, card_number, expiry, cvv) -> PaymentResult:
        number = "".join(ch for ch in str(card_number or "") if ch.isdigit())
        masked = mask(number)

        with self.store.tx() as tx:
            existing = tx.get("payments", order_id)
            if existing and existing.get("status") == "APPROVED":
                return PaymentResult(True, existing["reference"], "Already approved", existing["maskedCard"])

            outage = ""
            if os.getenv("PAYMENT_SANDBOX_OUTAGE", "0") == "1":
                outage = "Payment provider unavailable (PAYMENT_SANDBOX_OUTAGE=1)"
            elif number.endswith("0119"):
                state = tx.get("sandbox", f"outage-{order_id}", {"calls": 0})
                state["calls"] += 1
                tx.put("sandbox", f"outage-{order_id}", state)  # committed even though we then raise
                if state["calls"] <= 2:
                    outage = "Payment provider timed out (sandbox card 0119)"

        if outage:
            raise PaymentServiceUnavailable(outage)

        if not cardholder or len(number) < 12 or not luhn_ok(number):
            result = PaymentResult(False, "", "Card number is not valid", masked)
        elif not expiry_ok(expiry):
            result = PaymentResult(False, "", "Card has expired or expiry date is invalid", masked)
        elif not (cvv and str(cvv).isdigit() and len(str(cvv)) in (3, 4)):
            result = PaymentResult(False, "", "Security code is not valid", masked)
        elif number.endswith("9995") and not self._declined_before(order_id):
            result = PaymentResult(False, "", DECLINES["9995"], masked)
        elif number.endswith("0002"):
            result = PaymentResult(False, "", DECLINES["0002"], masked)
        else:
            result = PaymentResult(True, "PAY-" + uuid.uuid4().hex[:12].upper(), "Approved", masked)

        with self.store.tx() as tx:
            record = tx.get("payments", order_id, {"orderId": order_id, "attempts": []})
            record["attempts"].append({"at": now_iso(), "amount": amount, "approved": result.approved,
                                       "reason": result.reason, "maskedCard": masked})
            if result.approved:
                record.update(status="APPROVED", reference=result.reference, maskedCard=masked,
                              amount=amount, approvedAt=now_iso())
            else:
                record.setdefault("status", "DECLINED")
            tx.put("payments", order_id, record)
        return result
