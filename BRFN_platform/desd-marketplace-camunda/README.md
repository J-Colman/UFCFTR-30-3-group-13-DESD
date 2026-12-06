# DESD Marketplace – Camunda 8 job workers (camunda-orchestration-sdk, REST API v2)

The group's F1 and F2 models, delivery-options DMN and forms, automated with Python job workers. The workers use `camunda-orchestration-sdk` and connect with:

```
CAMUNDA_REST_ADDRESS=http://localhost:8080
CAMUNDA_REST_ADDRESS_EXACT=true
CAMUNDA_AUTH_STRATEGY=NONE
```

**Tested end to end** against a real Camunda **8.10.12** cluster (REST API v2, no auth). The SDK was tested at versions **10.0.0** and **10.2.3**. The integration tests deploy everything, run the real workers and complete every user task through the REST API.

**Version support.** The `/v2` REST API and this SDK exist from **Camunda 8.8 onwards**, so 8.8 is the lowest version this setup can run on. The models pass Camunda's compatibility lint for 8.8, 8.9, 8.10 and 8.11.

## Layout

```
bpmn/        f1-checkout.bpmn  f2-payment.bpmn  auth-customer.bpmn
dmn/         delivery-options.dmn
forms/       12 Camunda forms (the group's 11 + form-choose-delivery-option)
docs/        strategic-bpmn.bpmn            (documentation only - not deployed)
workers.py   async job handlers, WORKERS dict, register_workers(client)
main.py      runs all workers (reads CAMUNDA_* from the environment / .env)
cli.py       deploy | start | status | reset-data | set-stock
marketplace/ business logic (plain Python, unit-tested) + SQLite sandbox store + payment sandbox
tests/       test_handlers.py, test_models.py   (no cluster needed)
             test_order_process.py              (integration, needs a running cluster)
tools/       validate-models.js (Camunda lint, DMN, form schema), model_auth.py
scripts/     start-local-camunda.sh (alternative to c8ctl)
```

## Run it

```bash
c8ctl cluster start                      # local cluster on http://localhost:8080 (Operate/Tasklist UI)
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env

python -m pytest -q                      # unit + model tests + 3 integration scenarios
python cli.py deploy                     # forms + DMN + 3 processes in one deployment
python main.py                           # workers - leave running
python cli.py start                      # second terminal: F1 as logged-in Alice, demo basket
python cli.py start --guest              # runs Authenticate Customer (alice@example.com / Password123!)
python cli.py status                     # stock, orders, commission ledger, e-mails, audit log
```

Then complete the tasks in Tasklist: `http://localhost:8080/tasklist`.

`RUN_SLOW=1 python -m pytest -k recovers` also runs the payment-outage scenario. It takes about 2 minutes because it waits for two *Wait 1 min* timers.

## Workers (`workers.py`)

| Job type | Process | What it does |
|---|---|---|
| `job-check-credentials` | Authenticate Customer | PBKDF2 password check; sets `loggedIn`, `loginAttempts`; wipes `password` |
| `job-create-account` | Authenticate Customer | creates the customer from `form-signup` |
| `job-check-stock` | F1 | applies the updated basket after *Continue*; sets `stockStatus` = EMPTY / PARTIAL / ALL_AVAILABLE |
| `job-show-unavailable-items` | F1 | builds `updatedBasket` (cut to available stock) |
| `job-identify-producers` | F1 | builds `producers` (with `offersDelivery`) for the DMN multi-instance |
| `job-prepare-order-summary` | F1 | applies `deliveryMethod` per producer using `deliveryOptions`; sets `orderTotal` |
| `job-reserve-stock` | F1 | all-or-nothing reservation; BPMN error `STOCK_UNAVAILABLE` |
| `job-create-order` | F1 | `orderId = ORD-<process instance key>` |
| `job-split-by-producer` | F1 | `producerOrders` [{producer, total, items, deliveryMethod}] |
| `job-publish-order-ready` | F1 | publishes `OrderReadyForPayment` (key `orderId`) → starts F2 |
| `submit-payment` | F2 | sandbox payment service; BPMN error `PAYMENT_SERVICE_UNAVAILABLE` |
| `release-stock` | F2 | releases the reservation, order PAYMENT_FAILED |
| `update-inventory` / `confirm-order` / `notify-producers` / `record-commission` | F2 | parallel completion |

**No worker needed (the engine runs these itself):**
- *Determine Delivery Options* is a DMN business rule task.
- *Calculate Producer Amounts and Commission*, *Count Retry* and *Set Unavailable Message* are FEEL script tasks.

That is why the skeleton's `determine_delivery_options` handler was dropped.

**How handler results are treated:**
- `ProcessError` raised in `marketplace/` becomes `JobError`, a BPMN error caught by the model.
- Any other exception fails the job. Zeebe retries it, then raises an incident in Operate.
- Every handler is safe to run twice.

## Changes to the group's files (only what is needed to run)

1. **F2 `retry_or_cancel`** – added the output mapping `paymentDecision`. The existing `retryCount = 0` mapping meant only mapped variables were kept, so *Retry?* always went to "No".
2. **`bpmn/auth-customer.bpmn`** – the `process-auth-customer` process that F1's call activity calls. It is built from the group's login-or-signup, login and signup forms. Its job type is `job-check-credentials`, as in the skeleton.
3. **`forms/form-choose-delivery-option.form`** – F1 links this form id, but the form was missing. It has one radio field, `deliveryMethod` (collection / delivery).
4. **`declineCount` and `retryCount`** are set to 0 in the F1 → F2 message, so F2's gateways never compare `null`.

The basket is supplied when F1 starts (`cli.py start --basket PR001:2,PR007:1`), because the group's Browse Products and Add to basket forms have no product field.

## Demo paths

| Path | How |
|---|---|
| Happy path | `cli.py start`, choose delivery, pay with `4242 4242 4242 4242` |
| Guest login / sign-up / auth failed | `cli.py start --guest`. Wrong password 3× → Authentication failed |
| Unavailable items | `cli.py start --basket PR003:1,PR007:5,PR001:1` → *Continue with updated basket* |
| Stock changed at reservation | At Review Order, run `cli.py set-stock PR007 0`, then confirm |
| Decline, then retry succeeds | card `4000 0000 0000 9995` |
| Three declines → Payment failed | card `4000 0000 0000 0002`, then *Try again* twice |
| Service down, then recovers | card `4000 0000 0000 0119` |
| Retries exhausted | run `main.py` with `PAYMENT_SANDBOX_OUTAGE=1` |
