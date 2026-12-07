"""
Checks the Camunda SaaS connection step by step without starting the workers.

Run from the repository root:   python automation/check_connection.py
Prints the address being used, whether a token was issued, and what the cluster
answered. The client secret is never printed.
"""
import os
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))

address = (os.getenv("CAMUNDA_REST_ADDRESS") or os.getenv("ZEEBE_REST_ADDRESS") or "").rstrip("/")
oauth_url = os.getenv("CAMUNDA_OAUTH_URL", "https://login.cloud.camunda.io/oauth/token")
audience = os.getenv("CAMUNDA_TOKEN_AUDIENCE", "zeebe.camunda.io")
client_id = os.getenv("CAMUNDA_CLIENT_ID") or os.getenv("ZEEBE_CLIENT_ID")
client_secret = os.getenv("CAMUNDA_CLIENT_SECRET") or os.getenv("ZEEBE_CLIENT_SECRET")

print(f"REST address : {address or '(not set)'}")
print(f"OAuth URL    : {oauth_url}")
print(f"Audience     : {audience}")
print(f"Client id    : {'set' if client_id else '(not set)'}   Client secret: {'set' if client_secret else '(not set)'}")
if not (address and client_id and client_secret):
    sys.exit("\nMissing values: check automation/.env")

print("\n1) Requesting an OAuth token...")
resp = httpx.post(oauth_url, data={"grant_type": "client_credentials", "client_id": client_id,
                                   "client_secret": client_secret, "audience": audience}, timeout=20)
print(f"   HTTP {resp.status_code}, content-type {resp.headers.get('content-type')}")
if resp.status_code != 200 or "json" not in resp.headers.get("content-type", ""):
    sys.exit(f"   Token request failed. First 300 characters of the reply:\n   {resp.text[:300]}")
token = resp.json()["access_token"]
print("   Token OK")

base = address if address.endswith("/v2") else address + "/v2"
print(f"\n2) Calling {base}/topology ...")
resp = httpx.get(f"{base}/topology", headers={"Authorization": f"Bearer {token}"}, timeout=20)
print(f"   HTTP {resp.status_code}, content-type {resp.headers.get('content-type')}")
if resp.status_code == 200 and "json" in resp.headers.get("content-type", ""):
    info = resp.json()
    print(f"   Connected. Cluster version {info.get('gatewayVersion')}, {info.get('clusterSize')} broker(s).")
    print("\nAll good: python automation/main.py should now poll without errors.")
else:
    print(f"   First 300 characters of the reply:\n   {resp.text[:300]!r}")
    sys.exit("\nThe cluster did not answer with JSON. CAMUNDA_REST_ADDRESS is almost certainly wrong: "
             "use ZEEBE_REST_ADDRESS from your downloaded credentials file "
             "(https://<region>.zeebe.camunda.io/<cluster-id>).")
