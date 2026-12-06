# Bristol Regional Food Network — Digital Marketplace

## UFCFTR-30-3 Distributed and Enterprise Software Development

The Bristol Regional Food Network is a community digital marketplace connecting around 40 local food producers with consumers within 20 miles of Bristol, helping small producers reach customers beyond farmers’ markets and farm-gate sales. It lets producers list seasonal products and manage availability, while customers browse by category, place single or multi-vendor orders, and check out through a sandbox payment service, with traceability, food-miles reporting and surplus-produce features.

## The Team — Group 13

| Name | GitHub Handle | Role |
| --- | --- | --- |
| Joshua | [@J-Colman](https://github.com/J-Colman) | Lead / Integration / BPMN |
| Izzy | [@Awesometeapot1](https://github.com/Awesometeapot1) | Business Analyst / Requirements / F2 BPMN|
| Ada | [@aido77](https://github.com/aido77) | BPMN Modeller / Camunda Automation |
| Aman | [@N30NW1LD-2005](https://github.com/N30NW1LD-2005) | Product Owner / Planning, Camunda Forms |
| Yonas | [@yonas1212](https://github.com/yonas1212) | Modelling / Analysis |

---

## Case 2 — Customer Multi-Vendor Order, Checkout and Payment

Chosen use case: **Case 2**.

The two major functionalities are confirmed with the module team (Dr Khoa Phung, 26 October 2026):

- **F1 — Multi-vendor order assembly, stock validation and checkout**
- **F2 — Payment, 5% commission and producer notification**

Both functionalities are scoped from Case 2. See [docs/planning/scope.md](docs/planning/scope.md) for the boundaries and assumptions.

---

## Repository Structure

```text
UFCFTR-30-3-group-13-DESD/
├── README.md
├── requirements.txt
├── .gitignore
├── .vscode/                     # F5 launch configs and tasks (run workers, tests, reset data)
├── automation/
    ├── main.py                  # entry point: deploys the models, runs all workers, watches Tasklist
    ├── workers.py               # job type -> handler mapping
    ├── test_workers.py          # unit tests for every handler (no Camunda needed)
    ├── simulate_customer.py     # automatic customer: clicks through Tasklist for 8 scenarios
    ├── .env.example
    ├── brfn/
        ├── camunda.py           # Camunda 8 REST (v2) client: local, basic auth or SaaS OAuth
        ├── handlers.py          # one function per job type (F1, F2, Authenticate Customer)
        ├── runtime.py           # worker threads + Tasklist watcher (terminal log, auto-assign)
        ├── store.py             # sandbox marketplace data (data/store.json)
        └── console.py
    └── data/
        └── seed.json            # products, producers, demo accounts, business rules
├── docs/
    └── analysis/
        ├── stakeholder-analysis.docx
        └── traceability-matrix.docx
    └── assessment/
        ├── assessment-brief-task-1.pdf
        ├── case-study.pdf
        ├── contributions-matrix-draft.docx
        └── task-1-use-cases.pdf
    └── meetings/
        └── meeting-notes-04-11-2026.docx
    └── planning/
        ├── gantt-chart.png
        ├── master-backlog-sprint-3.pdf
        ├── major-processes-list.md
        ├── moscow-prioritisation.md
        ├── scope.md
        ├── sprint-1-checklist.png
        ├── sprint-1-week-1-plan.md
        ├── sprint-2-checklist.png
        ├── start on the requirements.docx
        ├── start_on_the_requirements_shortened.docx
        └── Whats to be done.txt
└── models/
    └── camunda/
        └── bpmn/
            └── sub-processes/
                ├── bpmn-authenticate-customer.bpmn
                └── bpmn-authenticate-customer.png
            ├── operational-bpmn-f1-checkout.bpmn
            ├── operational-bpmn-f1-checkout.png
            ├── operational-bpmn-f2-payment.bpmn
            ├── operational-bpmn-f2-payment.png
            ├── strategic-bpmn.bpmn
            └── strategic-bpmn.png
        └── dmn/
            └── delivery-options-table.dmn
        └── tools/                   # upgrade_models.py, build_forms.py and the Web Modeler originals
        └── forms/
            ├── add-to-basket.form
            ├── amend-basket.form
            ├── browse-products.form
            ├── choose-delivery-options.form
            ├── enter-payment-details.form
            ├── login-or-signup.form
            ├── login.form
            ├── order-confirmation.form
            ├── order-not-completed.form
            ├── proceed-to-checkout.form
            ├── retry-or-cancel-payment.form
            ├── review-order.form
            ├── sign-up.form
            └── start-shopping.form
    └── istar
        ├── brfn-istar-SD1.text
        ├── brfn-istar-SR1.text
        ├── Goal_Diagram_i*SD1_Model_Case_2.pdf
        └── Goal_Diagram_i*SR1_Model_Case_2.pdf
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
| Stakeholder Analysis | Izzy | [docs/analysis/stakeholder-analysis.docx](docs/analysis/stakeholder-analysis.docx) | ✅ Complete |
| FR/NFR Analysis (draft) | Izzy | [docs/planning/start on the requirements.docx](<docs/planning/start on the requirements.docx>) | Superseded by the shortened version |
| FR/NFR Analysis with Test Criteria | Izzy | [docs/planning/start_on_the_requirements_shortened.docx](docs/planning/start_on_the_requirements_shortened.docx) | ✅ Complete (#12) |
| Scope and Functionality Confirmation | Joshua | [docs/planning/scope.md](docs/planning/scope.md) | Confirmed with module team (#11) |
| Major Process List | Yonas | [docs/planning/major-processes.md](docs/planning/major-processes.md) | ✅ Complete (#5) |
| Traceability Matrix | Joshua | [docs/analysis/traceability-matrix.docx](docs/analysis/traceability-matrix.docx) | Sprint 2 version (#20) |
| i\* Strategic Dependency Model | Yonas | [models/istar/Goal_Diagram_i\*SD1_Model_Case_2.pdf](<models/istar/Goal_Diagram_i*SD1_Model_Case_2.pdf>) | ✅ Complete |
| i\* Strategic Dependency Source (piStar) | Yonas | [models/istar/brfn-istar-SD1.text](models/istar/brfn-istar-SD1.text) | ✅ Complete |
| i\* Strategic Rationale Model | Yonas | [models/istar/Goal_Diagram_i\*SR1_Model_Case_2.pdf](<models/istar/Goal_Diagram_i*SR1_Model_Case_2.pdf>) | ✅ Complete |
| i\* Strategic Rationale Source (piStar) | Yonas | [models/istar/brfn-istar-SR1.text](models/istar/brfn-istar-SR1.text) | ✅ Complete |
| Strategic BPMN | Ada | [models/camunda/bpmn/strategic-bpmn.bpmn](models/camunda/bpmn/strategic-bpmn.bpmn) | ✅ Complete (#4) |
| Strategic BPMN Image | Ada | [models/camunda/bpmn/strategic-bpmn.png](models/camunda/bpmn/strategic-bpmn.png) | ✅ Complete |
| Operational BPMN F1: Checkout | Joshua, Yonas | [models/camunda/bpmn/operational-bpmn-f1-checkout.bpmn](models/camunda/bpmn/operational-bpmn-f1-checkout.bpmn) | Deployed and tested in Camunda |
| Operational BPMN F1 Image | Joshua, Yonas | [models/camunda/bpmn/operational-bpmn-f1-checkout.png](models/camunda/bpmn/operational-bpmn-f1-checkout.png) | ✅ Complete |
| Operational BPMN F2: Payment | Joshua, Izzy | [models/camunda/bpmn/operational-bpmn-f2-payment.bpmn](models/camunda/bpmn/operational-bpmn-f2-payment.bpmn) | Deployed and tested in Camunda 8.10 |
| Operational BPMN F2 Image | Joshua, Izzy | [models/camunda/bpmn/operational-bpmn-f2-payment.png](models/camunda/bpmn/operational-bpmn-f2-payment.png) | ✅ Complete |
| Authenticate Customer Sub-process | Joshua | [models/camunda/bpmn/sub-processes/bpmn-authenticate-customer.bpmn](models/camunda/bpmn/sub-processes/bpmn-authenticate-customer.bpmn) | Deployed and tested in Camunda |
| Authenticate Customer Image | Joshua | [models/camunda/bpmn/sub-processes/bpmn-authenticate-customer.png](models/camunda/bpmn/sub-processes/bpmn-authenticate-customer.png) | ✅ Complete |
| Delivery Options Decision (DMN) | Joshua | [models/camunda/dmn/delivery-options-table.dmn](models/camunda/dmn/delivery-options-table.dmn) | Deployed and tested in Camunda |
| Camunda Forms (14) | Aman, Joshua, Yonas | [models/camunda/forms/](models/camunda/forms/) | ✅ Complete (generated by `models/camunda/tools/build_forms.py`) |
| Job Workers | Ada, Aman, Yonas | [automation/brfn/handlers.py](automation/brfn/handlers.py) | ✅ All 17 job types implemented |
| Worker Entry Point | Ada, Aman, Joshua, Yonas | [automation/main.py](automation/main.py) | ✅ Complete |
| Worker Tests | Ada, Aman, Yonas | [automation/test_workers.py](automation/test_workers.py) | ✅ 17 unit tests + 8 end-to-end scenarios |
| Python Dependencies | Ada, Aman | [requirements.txt](requirements.txt) | ✅ Complete |
| UML Use Case Diagram | Yonas | [models/uml/case-2-use-case-diagram.pdf](models/uml/case-2-use-case-diagram.pdf) | ✅ Complete |
| UML Class Diagram | Yonas | [models/uml/case-2-class-diagram.pdf](models/uml/case-2-class-diagram.pdf) | ✅ Complete |
| UML Component Diagram | Yonas | [models/uml/case-2-component-diagram.pdf](models/uml/case-2-component-diagram.pdf) | ✅ Complete |
| UML Sequence Diagram | Yonas | [models/uml/case-2-sequence-diagram.pdf](models/uml/case-2-sequence-diagram.pdf) | ✅ Complete |
| Master Backlog | Aman, Joshua | [docs/planning/master-backlog-sprint-3.pdf](docs/planning/master-backlog-sprint-3.pdf) | Sprint 3 version |
| MoSCoW Prioritisation | Aman | [docs/planning/moscow-prioritisation.md](docs/planning/moscow-prioritisation.md) | ✅ Complete |
| Sprint 1 Plan | Ada | [docs/planning/sprint-1-week-1-plan.md](docs/planning/sprint-1-week-1-plan.md) | ✅ Complete |
| Gantt Chart | Aman | [docs/planning/gantt-chart.png](docs/planning/gantt-chart.png) | ✅ Complete |
| Sprint 1 Checklist | Aman | [docs/planning/sprint-1-checklist.png](docs/planning/sprint-1-checklist.png) | ✅ Complete |
| Sprint 2 Checklist | Aman | [docs/planning/sprint-2-checklist.png](docs/planning/sprint-2-checklist.png) | ✅ Complete |
| Meeting Notes (4 Nov) | Joshua | [docs/meetings/meeting-notes-04-11-2026.docx](docs/meetings/meeting-notes-04-11-2026.docx) | ✅ Complete |
| Contribution Matrix | Joshua | [docs/assessment/contributions-matrix-draft.docx](docs/assessment/contributions-matrix-draft.docx) | Pending group agreement and signatures (#9) |
| Kanban Board: Sprint 1 | Joshua | [GitHub Project 4](https://github.com/users/J-Colman/projects/4) | ✅ Complete |
| Kanban Board: Sprint 2 | Joshua, Ada | [GitHub Project 6](https://github.com/users/J-Colman/projects/6) | ✅ Complete |
| Kanban Board: Sprint 3 | Joshua, Ada | [GitHub Project 7](https://github.com/users/J-Colman/projects/7) | 🟡 In progress |
| README | Joshua | [README.md](README.md) | Updated |

---

## Project Management

- [Kanban Board - Sprint 1](https://github.com/users/J-Colman/projects/4)
- [Kanban Board - Sprint 2](https://github.com/users/J-Colman/projects/6)
- [Kanban Board - Sprint 3](https://github.com/users/J-Colman/projects/7)
- [Traceability Matrix](docs/analysis/traceability-matrix.docx)
- [Contribution Matrix](docs/assessment/contributions-matrix-draft.docx)
- [Gantt Chart](docs/planning/gantt-chart.png)
- [Master Backlog](docs/planning/master-backlog-sprint-3.pdf)

---

## Process Automation

F1 (checkout), F2 (payment) and the Authenticate Customer sub-process run on **Camunda 8.10+**, locally (Camunda 8 Run) or on the team SaaS cluster. Customers complete user tasks in **Tasklist**; every service task is handled by the Python workers in `automation/`, which talk to Camunda's REST API.

### Run it from VS Code
1. Start Camunda 8 Run (`./start.sh` in its folder) and check http://localhost:8080 opens (`demo` / `demo`).
2. Open this repository folder in VS Code, then in a terminal:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate          # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   cd automation
   python main.py                     # or press F5 -> "BRFN: run workers (deploy models + open Camunda)"
   ```
   `main.py` deploys the 3 BPMN models, the DMN and the 14 forms, starts the workers and opens Tasklist and Operate.
3. In Tasklist: switch on **Auto-select first available task**, go to **Processes**, start **Operational BPMN 1 – … Checkout** and work through the forms. F2 starts by itself when the customer confirms the order (message `OrderReadyForPayment`); never start F2 or Authenticate Customer directly.
4. Follow each instance in Operate. The VS Code terminal prints one line per step: ⚙ worker did a step, ⏳ waiting for the customer, ✔ customer completed (with their choices), ⚠ BPMN error path.

Useful commands (in `automation/`): `python main.py --start guest|alice|bob`, `--status`, `--reset-data`, `--cancel-all`, `--hub`.
SaaS cluster: copy `automation/.env.example` to `automation/.env` and fill in the client credentials. Never commit `.env`.

### Customer journey
Start Shopping → Browse Products → Add to basket (several products at once, loop with *Keep shopping*) → Proceed to Checkout → [Log In or Sign Up → Log In / Sign Up] → [Amend Basket if stock is short] → Choose Delivery Option → Review Order → *(F2)* Enter Payment Details → [Retry or Cancel] → View Order Confirmation or Order Not Completed.

### Job types

| Process | Job type | Returns |
|---|---|---|
| Login | `job-check-credentials` | `credentialsValid`, `loggedIn`, `loginAttempts`, `customer`, `authMessage` (password cleared) |
| Login | `job-create-account` | `accountCreated`, `loggedIn`, `customer`, `signUpMessage` (password cleared) |
| F1 | `job-load-catalogue` | `catalogue`, `productOptions`, `basket`, `basketView`, `basketTotal`, `customer`, `activityLog` |
| F1 | `job-check-stock` | `stockStatus` (`EMPTY` / `PARTIAL` / `OK`), `stockCheck`, `basketView` |
| F1 | `job-show-unavailable-items` | `unavailableMessage`, adjusted `basket` |
| F1 | `job-identify-producers` | `producers` (with `offersDelivery` for the DMN), `producerNames` |
| F1 | `job-prepare-order-summary` | `orderSummary`, `orderLines`, `orderTotal`, `earliestFulfilment` (48 h lead time) |
| F1 | `job-reserve-stock` | `stockReserved` or BPMN error `STOCK_UNAVAILABLE` |
| F1 | `job-create-order` | `order`, `orderId` |
| F1 | `job-split-by-producer` | `producerOrders` (`producer`, `total`, items) |
| F1 | `job-publish-order-ready` | publishes `OrderReadyForPayment` → starts F2 |
| F2 | `job-submit-payment` | `paymentStatus`, `declineCount`, `paymentReference` or BPMN error `PAYMENT_SERVICE_UNAVAILABLE` |
| F2 | `job-release-stock` | stock back on sale, `order.status = PAYMENT_FAILED` |
| F2 | `job-update-inventory` | `inventoryUpdate` (sold lines, low-stock list) |
| F2 | `job-confirm-order` | `order.status = CONFIRMED`, `customerNotification`, `settlementView` |
| F2 | `job-notify-producers` | one notification per producer (multi-instance) |
| F2 | `job-record-commission` | `commissionRecorded`, `commissionTotal` (5%, pending weekly settlement) |

### Testing
- Unit tests (no Camunda): `cd automation && python -m pytest -q` (17 tests).
- End to end (with `main.py` running): `python simulate_customer.py all` runs 8 scenarios: happy path, guest sign-up, unavailable items, stock change during reservation, 3 declined cards, payment-service outage, login retry, rejected sign-up. All pass on Camunda 8.10.12.

### Known limitations
- Sandbox payments only (test cards in the payment form); no live payment system or real card data.
- Camunda Forms cannot mask passwords or card numbers, and Camunda keeps submitted form values in its history. Use test data only. Task 2 handles these in Django.
- One delivery choice applies to the whole order, not per producer.
- Marketplace data is a JSON file (`automation/data/store.json`), not a database.

### Changes to the models
The executable BPMN models were updated from the Web Modeler exports in `models/camunda/tools/original/` by `models/camunda/tools/upgrade_models.py`. Each change is listed in [docs/model-changes-for-review.md](docs/model-changes-for-review.md) for the team to review (see the Academic Integrity Note).

---

## Academic Integrity Note

No AI-generated BPMN or i* diagrams. AI may be used for code only if usage is disclosed and understood. Work must be the group’s own, don’t share with other groups.

**AI use disclosure (automation).** The worker code in `automation/` (REST client, handlers, Tasklist watcher, tests, customer simulator), the form generator and the model upgrade script in `models/camunda/tools/` were written with help from Claude (Anthropic) and reviewed by Yonas. The BPMN changes that script makes are listed in [docs/model-changes-for-review.md](docs/model-changes-for-review.md); under the rule above, the team should review them and make or approve them in Web Modeler themselves before submission.
