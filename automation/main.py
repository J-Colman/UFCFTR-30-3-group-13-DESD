"""
Entry point for the BRFN Camunda 8 job workers.

Run from the repository root:
    python automation/main.py           start the workers
    python automation/main.py --check   only test the connection (token + cluster), then stop

Credentials come from the environment or from automation/.env (copy
automation/.env.example). Never commit either file.
"""
import asyncio
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

import httpx
from dotenv import load_dotenv

# Load automation/.env if it exists. Variables already exported in the shell win.
load_dotenv(Path(__file__).with_name(".env"))

from camunda_orchestration_sdk import CamundaAsyncClient  # noqa: E402

import store  # noqa: E402
from workers import WORKERS, register_workers  # noqa: E402


def rest_address() -> str:
    """The SaaS REST address, stopping early with a clear message if it has the wrong shape.
    It must be https://<region>.zeebe.camunda.io/<cluster-id>; the gRPC-style host
    https://<cluster-id>.<region>.zeebe.camunda.io returns no JSON."""
    address = (os.getenv("CAMUNDA_REST_ADDRESS") or os.getenv("ZEEBE_REST_ADDRESS") or "").rstrip("/")
    if not address:
        sys.exit("CAMUNDA_REST_ADDRESS is not set. Copy automation/.env.example to automation/.env and fill it in.")
    url = urlparse(address)
    if "camunda.io" in (url.hostname or "") and not url.path.removesuffix("/v2").strip("/"):
        sys.exit(f"CAMUNDA_REST_ADDRESS looks wrong: {address}\n"
                 "For Camunda SaaS it must end with your cluster id, e.g.\n"
                 "  https://bru-2.zeebe.camunda.io/12345678-abcd-...\n"
                 "Copy ZEEBE_REST_ADDRESS from the credentials file you downloaded for the API client.")
    return address


def check_connection(address: str) -> None:
    """Asks for an OAuth token, then calls /v2/topology. Never prints the client secret."""
    client_id = os.getenv("CAMUNDA_CLIENT_ID") or os.getenv("ZEEBE_CLIENT_ID")
    client_secret = os.getenv("CAMUNDA_CLIENT_SECRET") or os.getenv("ZEEBE_CLIENT_SECRET")
    if not (client_id and client_secret):
        sys.exit("CAMUNDA_CLIENT_ID or CAMUNDA_CLIENT_SECRET is missing: check automation/.env")
    print(f"REST address: {address}\n1) Requesting an OAuth token...")
    resp = httpx.post(os.getenv("CAMUNDA_OAUTH_URL", "https://login.cloud.camunda.io/oauth/token"),
                      data={"grant_type": "client_credentials", "client_id": client_id,
                            "client_secret": client_secret,
                            "audience": os.getenv("CAMUNDA_TOKEN_AUDIENCE", "zeebe.camunda.io")},
                      timeout=20)
    if resp.status_code != 200:
        sys.exit(f"   Token request failed (HTTP {resp.status_code}): {resp.text[:300]}")
    print("   Token OK\n2) Calling the cluster...")
    base = address if address.endswith("/v2") else address + "/v2"
    resp = httpx.get(f"{base}/topology", timeout=20,
                     headers={"Authorization": f'Bearer {resp.json()["access_token"]}'})
    if resp.status_code != 200 or "json" not in resp.headers.get("content-type", ""):
        sys.exit(f"   The cluster did not answer with JSON (HTTP {resp.status_code}): the address is "
                 "probably wrong. Use ZEEBE_REST_ADDRESS from your downloaded credentials file.")
    info = resp.json()
    print(f"   Connected: cluster version {info.get('gatewayVersion')}, {info.get('clusterSize')} broker(s).")


async def main() -> None:
    # Reads the cluster address and OAuth credentials from the environment.
    # The async context manager closes the client when the program exits.
    async with CamundaAsyncClient() as client:
        register_workers(client)
        print(f"Sandbox database: {store.init()}")
        print("  (python automation/manage.py status | audit | reset)")
        print(f"{len(WORKERS)} workers registered, waiting for Camunda jobs... (Ctrl+C to stop)")
        for job_type in WORKERS:
            print(f"  - {job_type}")
        await client.run_workers()  # keeps running so the workers can receive jobs


if __name__ == "__main__":
    address = rest_address()
    if "--check" in sys.argv:
        check_connection(address)
    else:
        asyncio.run(main())