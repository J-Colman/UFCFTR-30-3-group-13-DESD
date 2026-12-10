# Bristol Regional Food Network — Digital Marketplace

## UFCFTR-30-3 Distributed and Enterprise Software Development

The Bristol Regional Food Network is a community digital marketplace connecting around 40 local food producers with consumers within 20 miles of Bristol, helping small producers reach customers beyond farmers’ markets and farm-gate sales. It lets producers list seasonal products and manage availability, while customers browse by category, place single or multi-vendor orders, and check out through a sandbox payment service, with traceability, food-miles reporting and surplus-produce features.

## The Team — Group 13

| Name | GitHub Handle | Role |
| --- | --- | --- |
| Joshua | [@J-Colman](https://github.com/J-Colman) | Lead / Integration / BPMN / Camunda forms and Automation |
| Izzy | [@Awesometeapot1](https://github.com/Awesometeapot1) | Business Analyst / Requirements / F2 BPMN|
| Ada | [@aido77](https://github.com/aido77) | BPMN Modeller / Camunda Automation |
| Aman | [@N30NW1LD-2005](https://github.com/N30NW1LD-2005) | Product Owner / Planning / Camunda Forms / Camunda Automation |
| Yonas | [@yonas1212](https://github.com/yonas1212) | Modelling / Analysis / Camunda Automation|

---

## Case 2 — Customer Multi-Vendor Order, Checkout and Payment

Chosen use case: **Case 2**.

The two major functionalities are confirmed with the module team (Dr Khoa Phung, 26 October 2026):

- **F1 — Multi-vendor order assembly, stock validation and checkout**
- **F2 — Payment, 5% commission and producer notification**

Both functionalities are scoped from Case 2. See [docs/planning/scope.pdf](docs/planning/scope.pdf) ([docx](docs/planning/scope.docx)) for the boundaries and assumptions.

---

## Repository Structure

```text
UFCFTR-30-3-group-13-DESD/
├── README.md
├── requirements.txt
├── .gitignore
├── automation/
    ├── .env.example            (copy to .env with your own credentials; .env is never committed)
    ├── check_connection.py     (tests the cluster address and credentials)
    ├── main.py                 (starts the job workers)
    ├── manage.py               (status, audit, set-stock and reset for the sandbox database)
    ├── seed.json               (starting data: producers, products, test account) (AI assistance from Claude used here for filling in the catalogue data)
    ├── store.py                (SQLite sandbox database)
    ├── test_workers.py         (40 automated tests)
    ├── workers.py              (one handler per job type)
    └── data/                   (created on first run, git-ignored)
├── docs/
    └── analysis/
        ├── LESP analysis.pdf
        ├── stakeholder-analysis.docx
        ├── stakeholder-analysis.pdf
        ├── traceability-matrix.docx
        └── traceability-matrix.pdf
    └── assessment/
        ├── assessment-brief-task-1.pdf
        ├── case-study.pdf
        ├── contributions-matrix-draft.docx
        ├── contributions-matrix-draft.pdf
        └── task-1-use-cases.pdf
    └── meetings/
        ├── meeting-notes-04-11-2026.docx
        └── meeting-notes-04-11-2026.pdf
    └── planning/
        ├── gantt-chart.png
        ├── master-backlog-sprint-3.pdf
        ├── major-processes.md
        ├── moscow-prioritisation.docx
        ├── moscow-prioritisation.pdf
        ├── scope.docx
        ├── scope.pdf
        ├── sprint-1-checklist.png
        ├── sprint-1-week-1-plan.md
        ├── sprint-2-checklist.png
        ├── sprint-3-checklist.png
        ├── start on the requirements.docx
        ├── start on the requirements.pdf
        ├── start_on_the_requirements_shortened.docx
        ├── start_on_the_requirements_shortened.pdf
        └── Whats to be done.txt
└── models/
    └── camunda/
        └── archive/
            └── Operational BPMN (not split by Major functionality).bpmn   (earlier combined model, not deployed)
        └── bpmn/
            └── sub-processes/
                ├── bpmn-authenticate-customer.bpmn
                └── bpmn-authenticate-customer.png
            ├── Operational BPMN 1 - Multi-Vendor Order Assembly, Stock Validation, and Checkout.bpmn
            ├── Operational BPMN 1 - Multi-Vendor Order Assembly, Stock Validation, and Checkout.png
            ├── Operational BPMN 2 - Payment, Commission and Producer Notification.bpmn
            ├── Operational BPMN 2 - Payment, Commission and Producer Notification.png
            ├── strategic-bpmn.bpmn
            └── strategic-bpmn.png
        └── dmn/
            └── delivery-options-table.dmn
        └── forms/
            ├── Amend Basket.form
            ├── Browse Products.form
            ├── Choose Delivery Option.form
            ├── Enter Payment Details.form
            ├── Log In or Sign Up.form
            ├── Log In.form
            ├── Proceed to Checkout.form
            ├── Retry or Cancel Payment.form
            ├── Review Order.form
            └── Sign Up.form
    └── istar
        ├── istar-models-information.pdf
        ├── istar-sd-use-case-2.pdf
        ├── istar-sd-use-case-2.txt
        ├── istar-sr-use-case-2.pdf
        └── istar-sr-use-case-2.txt
    └── uml
        ├── case-2-class-diagram.pdf
        ├── case-2-component-diagram.pdf
        ├── case-2-sequence-diagram.pdf
        └── case-2-use-case-diagram.pdf

```

---

## Artefacts

| Artefact | Owner | Location | Status |
| --- | --- | --- | --- |
| Assessment Brief | Module team | [docs/assessment/assessment-brief-task-1.pdf](docs/assessment/assessment-brief-task-1.pdf) | 📄 Reference copy |
| Case Study | Module team | [docs/assessment/case-study.pdf](docs/assessment/case-study.pdf) | 📄 Reference copy |
| Task 1 Use Cases | Module team | [docs/assessment/task-1-use-cases.pdf](docs/assessment/task-1-use-cases.pdf) | 📄 Reference copy |
| LESP Analysis | Izzy | [docs/analysis/LESP analysis.pdf](<docs/analysis/LESP analysis.pdf>) | ✅ Complete |
| Stakeholder Analysis | Izzy | [docs/analysis/stakeholder-analysis.pdf](docs/analysis/stakeholder-analysis.pdf) ([docx](docs/analysis/stakeholder-analysis.docx)) | ✅ Complete |
| FR/NFR Analysis (draft) | Izzy | [docs/planning/start on the requirements.pdf](<docs/planning/start on the requirements.pdf>) ([docx](<docs/planning/start on the requirements.docx>)) | Superseded by the shortened version |
| FR/NFR Analysis with Test Criteria | Izzy | [docs/planning/start_on_the_requirements_shortened.pdf](docs/planning/start_on_the_requirements_shortened.pdf) ([docx](docs/planning/start_on_the_requirements_shortened.docx)) | ✅ Complete (#12) |
| Scope and Functionality Confirmation | Joshua | [docs/planning/scope.pdf](docs/planning/scope.pdf) ([docx](docs/planning/scope.docx)) | Confirmed with module team (#11) |
| Major Process List | Yonas | [docs/planning/major-processes.md](docs/planning/major-processes.md) | ✅ Complete (#5) |
| Traceability Matrix | Joshua | [docs/analysis/traceability-matrix.pdf](docs/analysis/traceability-matrix.pdf) ([docx](docs/analysis/traceability-matrix.docx)) | ✅ Complete (#20) |
| i\* Strategic Dependency Model | Yonas | [models/istar/istar-sd-use-case-2.pdf](models/istar/istar-sd-use-case-2.pdf) | ✅ Complete |
| i\* Strategic Dependency Source (piStar) | Yonas | [models/istar/istar-sd-use-case-2.txt](models/istar/istar-sd-use-case-2.txt) | ✅ Complete |
| i\* Strategic Rationale Model | Yonas | [models/istar/istar-sr-use-case-2.pdf](models/istar/istar-sr-use-case-2.pdf) | ✅ Complete |
| i\* Strategic Rationale Source (piStar) | Yonas | [models/istar/istar-sr-use-case-2.txt](models/istar/istar-sr-use-case-2.txt) | ✅ Complete |
| i\* Models Key Information | Yonas | [models/istar/istar-models-information.pdf](models/istar/istar-models-information.pdf) | ✅ Complete |
| Strategic BPMN | Ada | [models/camunda/bpmn/strategic-bpmn.bpmn](models/camunda/bpmn/strategic-bpmn.bpmn) | ✅ Complete (#4) |
| Strategic BPMN Image | Ada | [models/camunda/bpmn/strategic-bpmn.png](models/camunda/bpmn/strategic-bpmn.png) | ✅ Complete |
| Operational BPMN F1: Checkout | Joshua, Yonas, Aman | [models/camunda/bpmn/Operational BPMN 1 - Multi-Vendor Order Assembly, Stock Validation, and Checkout.bpmn](<models/camunda/bpmn/Operational BPMN 1 - Multi-Vendor Order Assembly, Stock Validation, and Checkout.bpmn>) | Deployed and tested in Camunda |
| Operational BPMN F1 Image | Joshua, Yonas, Aman | [models/camunda/bpmn/Operational BPMN 1 - Multi-Vendor Order Assembly, Stock Validation, and Checkout.png](<models/camunda/bpmn/Operational BPMN 1 - Multi-Vendor Order Assembly, Stock Validation, and Checkout.png>) | ✅ Complete |
| Operational BPMN F2: Payment | Joshua, Izzy | [models/camunda/bpmn/Operational BPMN 2 - Payment, Commission and Producer Notification.bpmn](<models/camunda/bpmn/Operational BPMN 2 - Payment, Commission and Producer Notification.bpmn>) | Deployed and tested in Camunda |
| Operational BPMN F2 Image | Joshua, Izzy | [models/camunda/bpmn/Operational BPMN 2 - Payment, Commission and Producer Notification.png](<models/camunda/bpmn/Operational BPMN 2 - Payment, Commission and Producer Notification.png>) | ✅ Complete |
| Authenticate Customer Sub-process | Joshua | [models/camunda/bpmn/sub-processes/bpmn-authenticate-customer.bpmn](models/camunda/bpmn/sub-processes/bpmn-authenticate-customer.bpmn) | Deployed and tested in Camunda |
| Authenticate Customer Image | Joshua | [models/camunda/bpmn/sub-processes/bpmn-authenticate-customer.png](models/camunda/bpmn/sub-processes/bpmn-authenticate-customer.png) | ✅ Complete |
| Delivery Options Decision (DMN) | Joshua | [models/camunda/dmn/delivery-options-table.dmn](models/camunda/dmn/delivery-options-table.dmn) | Deployed and tested in Camunda |
| Camunda Forms (10) | Aman, Joshua, Yonas | [models/camunda/forms/](models/camunda/forms/) | ✅ Complete, with validation |
| Job Workers (19 job types) | Ada, Aman, Yonas | [automation/workers.py](automation/workers.py) | ✅ Complete: login, F1 and F2 |
| Sandbox Database | Aman | [automation/store.py](automation/store.py) | ✅ Complete |
| Catalogue Seed Data | Aman | [automation/seed.json](automation/seed.json) | ✅ Complete (8 producers, 30 products) |
| Database Admin Commands | Aman | [automation/manage.py](automation/manage.py) | ✅ Complete |
| Connection Check | Aman | [automation/check_connection.py](automation/check_connection.py) | ✅ Complete |
| Worker Entry Point | Ada, Aman, Joshua | [automation/main.py](automation/main.py) | ✅ Complete |
| Worker Tests | Ada, Aman | [automation/test_workers.py](automation/test_workers.py) | ✅ Complete (40 tests) |
| Python Dependencies | Ada, Aman | [requirements.txt](requirements.txt) | ✅ Complete |
| UML Use Case Diagram | Yonas | [models/uml/case-2-use-case-diagram.pdf](models/uml/case-2-use-case-diagram.pdf) | ✅ Complete |
| UML Class Diagram | Yonas | [models/uml/case-2-class-diagram.pdf](models/uml/case-2-class-diagram.pdf) | ✅ Complete |
| UML Component Diagram | Yonas | [models/uml/case-2-component-diagram.pdf](models/uml/case-2-component-diagram.pdf) | ✅ Complete |
| UML Sequence Diagram | Yonas | [models/uml/case-2-sequence-diagram.pdf](models/uml/case-2-sequence-diagram.pdf) | ✅ Complete |
| Master Backlog | Aman, Joshua | [docs/planning/master-backlog-sprint-3.pdf](docs/planning/master-backlog-sprint-3.pdf) | ✅ Complete |
| MoSCoW Prioritisation | Aman | [docs/planning/moscow-prioritisation.pdf](docs/planning/moscow-prioritisation.pdf) ([docx](docs/planning/moscow-prioritisation.docx)) | ✅ Complete |
| Sprint 1 Plan | Ada | [docs/planning/sprint-1-week-1-plan.md](docs/planning/sprint-1-week-1-plan.md) | ✅ Complete |
| Gantt Chart | Aman | [docs/planning/gantt-chart.png](docs/planning/gantt-chart.png) | ✅ Complete |
| Sprint 1 Checklist | Aman | [docs/planning/sprint-1-checklist.png](docs/planning/sprint-1-checklist.png) | ✅ Complete |
| Sprint 2 Checklist | Aman | [docs/planning/sprint-2-checklist.png](docs/planning/sprint-2-checklist.png) | ✅ Complete |
| Sprint 3 Checklist | Aman | [docs/planning/sprint-3-checklist.png](docs/planning/sprint-3-checklist.png) | ✅ Complete |
| Meeting Notes (4 Nov) | Joshua | [docs/meetings/meeting-notes-04-11-2026.pdf](docs/meetings/meeting-notes-04-11-2026.pdf) ([docx](docs/meetings/meeting-notes-04-11-2026.docx)) | ✅ Complete |
| Contribution Matrix | Joshua | [docs/assessment/contributions-matrix-draft.pdf](docs/assessment/contributions-matrix-draft.pdf) ([docx](docs/assessment/contributions-matrix-draft.docx)) | Pending group agreement and signatures (#9) |
| Kanban Board: Sprint 1 | Joshua | [GitHub Project 4](https://github.com/users/J-Colman/projects/4) | ✅ Complete |
| Kanban Board: Sprint 2 | Joshua, Ada | [GitHub Project 6](https://github.com/users/J-Colman/projects/6) | ✅ Complete |
| Kanban Board: Sprint 3 | Joshua, Ada | [GitHub Project 7](https://github.com/users/J-Colman/projects/7) | ✅ Complete |
| README | Joshua, Aman | [README.md](README.md) | Updated |

---

## Project Management

- [Kanban Board - Sprint 1](https://github.com/users/J-Colman/projects/4)
- [Kanban Board - Sprint 2](https://github.com/users/J-Colman/projects/6)
- [Kanban Board - Sprint 3](https://github.com/users/J-Colman/projects/7)
- [Traceability Matrix](docs/analysis/traceability-matrix.pdf) ([docx](docs/analysis/traceability-matrix.docx))
- [Contribution Matrix](docs/assessment/contributions-matrix-draft.pdf) ([docx](docs/assessment/contributions-matrix-draft.docx))
- [Gantt Chart](docs/planning/gantt-chart.png)
- [Master Backlog](docs/planning/master-backlog-sprint-3.pdf)

---

## Process Automation

F1 and F2 run on Camunda 8 (SaaS cluster "UWE Frenchay 2026 : dev"). User tasks are completed in Tasklist and service tasks are handled by Python job workers in `automation/`.

**How the processes connect.** F1 starts when a customer visits the site. The shop is one page: Load Catalogue -> Browse Products (search, category filter, every product with a quantity to add, and the basket with editable quantities, Remove and a live total) -> Update Basket Summary -> Keep Shopping? (loop back, or go to checkout). Authenticate Customer is a call activity. Choose Delivery Option asks for a delivery address only when delivery is chosen, and the address is shown on Review Order and Enter Payment Details. On Review Order, Amend returns the customer to Browse Products with the basket still editable; Amend Basket is only used when the stock check finds unavailable items. At the end of F1, Publish Order Ready sends the `OrderReadyForPayment` message, which starts F2 through its message start event. Only one process may listen for that message, so older versions of F2 must be deleted in Operate.

**Deploy order** (Web Modeler, same cluster): Authenticate Customer sub-process -> delivery-options DMN -> forms -> F1 -> F2. Deploy each form before the process that uses it.

### Running the job workers

Requires Python 3.12+ and client credentials for the cluster (Camunda Console -> cluster -> API -> Create client).

```bash
python3 -m venv .venv
source .venv/bin/activate                     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp automation/.env.example automation/.env    # Windows: copy automation\.env.example automation\.env
python automation/check_connection.py         # optional: checks the address and credentials
python automation/main.py
```

Fill in `automation/.env` with the values from the credentials file downloaded when the API client was created: `CAMUNDA_REST_ADDRESS`, `CAMUNDA_CLIENT_ID`, `CAMUNDA_CLIENT_SECRET`, `CAMUNDA_OAUTH_URL`, `CAMUNDA_TOKEN_AUDIENCE`. For SaaS the REST address has the form `https://<region>.api.camunda.io/<cluster-id>` (or `https://<region>.zeebe.camunda.io/<cluster-id>`); `main.py` stops with a clear message if the cluster id is missing. Never commit `.env`.

On start-up the workers print the database path and the 19 job types they are listening for. A short burst of `Error polling: All connection attempts failed` at start-up is harmless if polling then continues.

### Job types

Implemented in `automation/workers.py`. All data lives in a SQLite sandbox database (`automation/store.py`, file `automation/data/marketplace.db`), created from `automation/seed.json` on first run (the database itself is git-ignored). All money is in pence, and every change to an order increases its revision number, which the audit trail records.

| Process | Job type | Returns | Status |
|---|---|---|---|
| Login | `job-check-credentials` | `credentialsValid`, `loginAttempts`, `loggedIn`, `customerId`, `customerName`, `customerEmail`; clears `password` | ✅ |
| Login | `job-create-account` | Same as above (or throws `AUTH_FAILED` if the email is taken) | ✅ |
| F1 | `job-load-catalogue` | `catalogueItems` (one row per product: details, `available`, `productCategory`, a `quantity` to add that starts at 0, and a category `heading` on the first product of each category), `catalogueOrder`, `categoryOptions` and `categoryFilter` (the Category dropdown), `productIndex` (for the "No products found" message), `basketItems`, `basketOrder` and `basketPrices` (the basket list and its live total), `basketTotal`, `basketSummary` | ✅ |
| F1 | `job-update-basket-summary` | `basket` (the basket rows with their edited quantities, minus removed ones, plus anything added from the catalogue), `basketSummary` (shown on the later forms) | ✅ |
| F1 | `job-check-stock` | `basket`, `stockStatus` (`EMPTY`, `PARTIAL`, `ALL_AVAILABLE`), `unavailableItems` | ✅ |
| F1 | `job-show-unavailable-items` | `unavailableMessage` (shown on Amend Basket), `updatedBasket` | ✅ |
| F1 | `job-identify-producers` | `producers` (with `offersDelivery`, `items`, `subtotal`; feeds the DMN), `basketSummary` | ✅ |
| F1 | `job-prepare-order-summary` | `producers` (with `deliveryMethod`, `deliveryFee`, `total`), `totalAmount`, `orderSummary` (with "Deliver to:" when something is delivered) | ✅ |
| F1 | `job-reserve-stock` | `reservationId` (or throws `STOCK_UNAVAILABLE`) | ✅ |
| F1 | `job-create-order` | `orderId`, `orderStatus`, `orderRevision`; records the delivery address in the audit trail | ✅ |
| F1 | `job-split-by-producer` | `producerOrders` (list with `producer`, `total`, `deliveryMethod`, `items`), `orderRevision` | ✅ |
| F1 | `job-publish-order-ready` | Publishes `OrderReadyForPayment` (correlation key `orderId`), which starts F2 | ✅ |
| F2 | `job-submit-payment` | `paymentStatus`, `declineCount`, `paymentFailureReason`, `transactionId`, `maskedCard`; clears card fields when approved (or throws `PAYMENT_SERVICE_UNAVAILABLE`) | ✅ |
| F2 | `job-release-stock` | `orderStatus`, `failureReason` (`CUSTOMER_CANCELLED`, `TOO_MANY_DECLINES`, `TIMED_OUT`); returns stock; clears card fields | ✅ |
| F2 | `job-update-inventory` | `inventoryUpdated` (commits the reservation) | ✅ |
| F2 | `job-confirm-order` | `orderStatus`, `customerNoticeQueued` (a simulated email is queued, never sent) | ✅ |
| F2 | `job-notify-producers` | Nothing; queues one simulated notice per producer, including the 48-hour prepare-by time | ✅ |
| F2 | `job-record-commission` | `totalCommission` (pence); one ledger entry per producer | ✅ |
| F2 | `job-alert-operator` | `operatorAlerted`; queues one simulated alert to the Marketplace Operator when payment retries run out | ✅ |

Each worker fetches only the variables it needs (`fetch_variables`), so, for example, Notify Producers never receives card details.

### Sandbox test data

| Login | Password |
|---|---|
| `test@example.com` | `Password1` |

| Card number | Behaviour |
|---|---|
| `4242 4242 4242 4242` | Approved |
| `4000 0000 0000 0002` | Always declined (three times ends the order) |
| `4000 0000 0000 9995` | Declined once (insufficient funds), approved on retry |
| `4000 0000 0000 0119` | Payment service unavailable on the first two calls, then approved |

Any expiry in the future (`MM/YY`) and any 3-digit CVV. The payment form checks the format as the customer types; the worker checks the card number (Luhn), the expiry and the CVV again.

**Catalogue** (`automation/seed.json`, fictional, built from the case study): 8 producers within 20 miles of Bristol city centre, each with town, postcode and food miles, and 30 products across the five case-study categories (vegetables, dairy, bakery, preserves, seasonal specialities). Each product has price, stock, organic status, allergens, harvest or made date, best-before date, seasonal availability and storage guidance. Dates are relative to the day the database is built. Browse Products lists them under category headings. Products that are out of season, past their best-before date or sold out are shown but cannot be chosen. Demo hooks: eggs (1 in stock) for partial stock, piccalilli (sold out), strawberries and asparagus (out of season). Producers that only offer collection: Mendip Dairy, Cotswold Edge Preserves and Portishead Orchard Co.

### Running a demo
1. Run `python automation/manage.py reset` to restore stock and move the harvest and best-before dates relative to today, then start the workers (`python automation/main.py`). Data now survives a restart.
2. Start an instance of F1 from Web Modeler or Operate.
3. Complete the user tasks in Tasklist. On Browse Products, search or pick a category, set quantities to add, edit or remove basket lines, and choose "Continue shopping" to come back with the basket updated, or "Go to checkout". Follow progress and variables in Operate.
4. `python automation/manage.py status` shows stock, orders with their revision, the commission ledger and the simulated notices. `python automation/manage.py audit ORD-…` prints one order's audit trail. `python automation/manage.py set-stock eggs 0` while Review Order is open demonstrates "Stock changed, re-check".

### Testing
`python -m pytest automation/` runs the worker unit tests. They need no cluster: every handler is called with a fake job against a fresh temporary database. The 40 tests cover login, sign-up and password hashing, the shop page, the basket list (edit, remove, add more), the category options and a basket built while a category or search filter is on, the delivery address on Review Order and in the audit trail (and its absence on collection orders), stock checks (partial, empty, sold out, past best-before), stock reservation and "Stock changed, re-check", order revisions, every sandbox payment outcome, the operator alert when payment retries run out, stock release, commission and simulated notices on a complete order, retried jobs that must not repeat their work (idempotency) and a worker restart. Consistency tests read the model files and check that every job type in the BPMN files has a worker (and every worker a job type), that Browse Products has its two dynamic lists (`catalogueItems` with a `quantity`, `basketItems` with `quantity` and `remove`, neither allowing rows to be added or deleted), the category dropdown and the `nextStep` choice, and that the payment form accepts a 3-digit CVV.

### Known limitations
- Data is held in a local SQLite file (`automation/data/marketplace.db`, not committed). Task 2 replaces it with Django models and Postgres.
- Customer and producer emails are simulated: they are recorded as `QUEUED_SIMULATED`, never sent, and the system does not claim anyone received them.
- Camunda Forms cannot mask passwords or card numbers, so use test data only. Card fields and passwords are overwritten with null as soon as they are used, but Operate's history may still show the earlier values. Production would tokenise cards in the browser, so card numbers never reach the process engine.
- One delivery choice applies to the whole order. Producers that do not deliver stay on collection.
- Browse Products lists every product on one page under category headings. The search (name, category, producer or town) and the Category dropdown hide the rows that do not match, but never a row with a quantity typed in: Camunda Forms does not submit hidden fields, so hiding it would lose that quantity.
- The basket list and the catalogue only change rows when the form is submitted ("Continue shopping"), because a form cannot run a worker. What updates as you type: the basket total, the "N available" stock (stock minus the basket minus what you are adding) and the quantity limits. That stock figure is only this customer's view; Check Stock and Reserve Stock are the real checks at checkout.
- Removing a basket line is a Remove checkbox (or quantity 0), not a delete button: the worker matches rows to products by position, so deleting a row would shift the rows below it onto the wrong products.
- Inside the form a dynamic list's variable holds only its input fields, so the form gets read-only copies (`productIndex`, `basketPrices`, `catalogueOrder`, `basketOrder`) for the expressions outside each list.

---

## Academic Integrity Note

No AI-generated BPMN or i* diagrams. AI may be used for code only if usage is disclosed and understood. The job workers in `automation/` were reviewed and partly written with help from Claude (Anthropic); every function has been read, tested and can be explained by its owner. We also had AI assistance in filling in the marketplace catalogue items and their prices, allergens and basically all of the product information.
