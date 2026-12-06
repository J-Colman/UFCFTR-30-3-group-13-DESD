# BPMN model changes for team review

The workers in `automation/` need a few changes to the Web Modeler models. They are applied by
`models/camunda/tools/upgrade_models.py` to the exports kept in `models/camunda/tools/original/`.

**Academic integrity:** the module does not allow AI-generated BPMN. These changes were produced with AI help, so the
modelling owners (Joshua, Izzy, Ada, Yonas) should check each one and redo or approve it in Web Modeler, then
export the result over the files in `models/camunda/bpmn/`. All element ids, names and layout of the
existing elements are kept.

## F1 – Checkout (`operational-bpmn-f1-checkout.bpmn`)
| # | Change | Why |
|---|---|---|
| 1 | Start event *Visits site* links form `form-start-shopping` | Orders can be started from Tasklist (Alice / Bob / guest) |
| 2 | New service task **Load Catalogue and Basket** (`job-load-catalogue`) between the browse merge gateway and *Browse Products* | Every browse shows live stock, the basket and the activity log |
| 3 | *Add to basket*: input `items = null`; output `basket` merges the multi-item list and adds quantities of the same product | Several products in one form, no duplicate basket lines |
| 4 | *Proceed to Checkout*: inputs `basketView`, `basketTotal` (FEEL from `basket` and `catalogue`) | The customer sees what they are checking out |
| 5 | Removed one unused error definition | Lint warning |

## F2 – Payment (`operational-bpmn-f2-payment.bpmn`)
| # | Change | Why |
|---|---|---|
| 1 | *Enter Payment Details*: inputs for the card fields; output `paymentCard` = sandbox token + last 4 digits + expiry | Card number and CVV do not become process variables |
| 2 | *Too many declines?* condition `=declineCount != null and declineCount >= 3` | **Bug fix:** an outage before any decline caused an incident (`declineCount` did not exist) |
| 3 | *Calculate Producer Amounts and Commission*: commission and producer amount rounded with `decimal(…, 2)`; `producerId` added | Amounts in pence |
| 4 | New user task **View Order Confirmation** (`form-order-confirmation`) before *Order placed*; pool and lanes widened by 150 px | The customer gets a receipt |
| 5 | New user task **Order Not Completed** (`form-order-not-completed`) between *Release Stock* and *Payment failed* | The customer is told why the order stopped |
| 6 | Removed unused error definitions | Lint warnings |

## Authenticate Customer (`sub-processes/bpmn-authenticate-customer.bpmn`)
| # | Change | Why |
|---|---|---|
| 1 | New gateway **Account created?** after *Create Account* (`=accountCreated = true`); *No* returns to *Sign Up Form* through a new merge gateway | A rejected sign-up (email already used, password under 8 characters) no longer continues without a customer |

All three models: `executionPlatformVersion` 8.10.0. They pass `bpmnlint` with the Camunda 8.10 compatibility rules
and were run end to end on Camunda 8.10.12 (`python automation/simulate_customer.py all`).
