# BRFN Platform – F1 Checkout and F2 Payment on Camunda 8.10+

One self-contained project: the executable BPMN models, DMN, 14 Tasklist forms and the Python
workers that run every service task. Tested end to end on **Camunda 8.10.12** (8 customer
scenarios) with 17 unit tests.

## Folder layout
```
BRFN_platform/
├── main.py                 start here: deploys models + forms, runs all workers, watches Tasklist
├── simulate_customer.py    automatic customer that clicks through Tasklist (8 scenarios)
├── marketplace/            ALL AUTOMATION CODE (the job workers)
│   ├── camunda.py          Camunda 8 REST (v2) client: local, basic auth or SaaS OAuth
│   ├── handlers.py         one function per job type (F1, F2, Authenticate Customer)
│   ├── runtime.py          worker threads + Tasklist watcher (terminal log, auto-assign)
│   ├── store.py            sandbox marketplace data (stock, accounts, orders, ledger)
│   ├── console.py          coloured terminal output
│   ├── workers.py          job type -> handler list (python -m marketplace.workers)
│   └── data/seed.json      products, producers, demo accounts, business rules (store.json created at run time)
├── models/                 what is deployed to Camunda
│   ├── bpmn/               operational-bpmn-f1-checkout · operational-bpmn-f2-payment · sub-processes/bpmn-authenticate-customer
│   ├── dmn/                delivery-options-table.dmn
│   └── forms/              14 forms
├── tests/test_handlers.py  17 unit tests for the automation
├── tools/                  upgrade_models.py + original/ (Web Modeler exports) · build_forms.py
├── scripts/start-local-camunda.sh
├── docs/                   screenshots of every form · model-changes-for-review.md
└── .vscode/                F5 launch configs and tasks
```

## Run it (VS Code)
1. Start Camunda 8 Run and check http://localhost:8080 opens (`demo` / `demo`).
2. Open the **BRFN_platform** folder in VS Code and, in a terminal:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate              # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   python -m pytest -q tests               # 17 passed
   python main.py --start alice           # or press F5 -> "BRFN: run workers + start an order as Alice"
   ```
3. In Tasklist, switch on **Auto-select first available task**, open **Tasks** and complete the forms:
   Browse Products → Add to basket (several products, *Go to checkout*) → Proceed to Checkout → Choose Delivery Option →
   Review Order (**Confirm**) → *F2 starts by itself* → Enter Payment Details (`4242 4242 4242 4242`, `12/28`, `123`) →
   **View Order Confirmation**.
4. Run only **one** `main.py` at a time, and start orders only with **Operational BPMN 1 – … Checkout**
   (or `--start`). F2 and Authenticate Customer are started by the checkout itself.

| Command | Does |
|---|---|
| `python main.py` | deploy, run workers, open Tasklist and Operate |
| `python main.py --start alice\|bob\|guest` | the same, and start an order |
| `python main.py --status` | stock, orders, commission ledger, notifications |
| `python main.py --reset-data` | restore stock, accounts and orders from `marketplace/data/seed.json` |
| `python main.py --cancel-all` | cancel every running order and return reserved stock |
| `python simulate_customer.py all` | automatic customer for all scenarios (with `main.py` running) |

Terminal legend: ⚙ worker step · ⏳ waiting for the customer · ✔ customer completed (with their choices) · ⚠ BPMN error path.

## Test data (sandbox only)
- Accounts `alice@example.com`, `bob@example.com`, password `Password123!`
- Cards `4242 4242 4242 4242` approve · `4000 0000 0000 0002` decline · `4000 0000 0000 0119` service down
- Crown Prince squash is out of stock (tests Amend Basket); honey has 3 left.

## Paths covered
Happy path · guest sign-up (rejected duplicate email) · login retry and 3 failures · unavailable items → Amend Basket ·
stock change during reservation · checkout timeouts · 3 declines → stock released → Order Not Completed ·
payment-service outage → automatic retries → new card · confirmation, producer notifications and 5% commission.

## Model changes
`tools/upgrade_models.py` turns the Web Modeler exports in `tools/original/` into the executable models; every change is
listed in `docs/model-changes-for-review.md`. The module does not allow AI-generated BPMN, so the modelling owners should
review those changes and make or approve them in Web Modeler. The worker code and tools were written with help from
Claude (Anthropic): disclose this as the README of the team repository says.
