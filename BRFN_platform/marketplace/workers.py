"""Job workers for F1 (checkout), F2 (payment) and the Authenticate Customer sub-process.

The handlers live in marketplace/handlers.py and are run by main.py (python -m marketplace.workers lists them)
(REST API, Camunda 8.10+). This module keeps the original name and exposes the same
job-type -> handler mapping that the team's first version used, so anything that imports
`WORKERS` from here keeps working.

Every job type in the BPMN models has a real implementation:

    Authenticate Customer   job-check-credentials, job-create-account
    F1 Checkout             job-load-catalogue, job-check-stock, job-show-unavailable-items,
                            job-identify-producers, job-prepare-order-summary, job-reserve-stock,
                            job-create-order, job-split-by-producer, job-publish-order-ready
    F2 Payment              job-submit-payment, job-release-stock, job-update-inventory,
                            job-confirm-order, job-notify-producers, job-record-commission
"""
from marketplace.handlers import JOBS

WORKERS = {job_type: handler for job_type, (_flow, _name, handler, _needs_client) in JOBS.items()}

if __name__ == "__main__":
    for job_type, (flow, name, _h, _c) in JOBS.items():
        print(f"{flow:<5} {job_type:<28} {name}")
