"""Small Camunda 8 REST (v2) client used by the workers, the watcher and main.py.

Works with a local Camunda 8 Run (no auth needed) and, if credentials are in .env,
with HTTP basic auth or a SaaS cluster (OAuth client credentials).
"""
from __future__ import annotations

import json
import os
import pathlib
import time

import httpx

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_env(path: pathlib.Path = ROOT / ".env") -> None:
    """Read KEY=VALUE lines from .env without overriding real environment variables."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


class CamundaError(RuntimeError):
    pass


HUB_URL = "https://console.camunda.io"


def env(*names: str, default: str | None = None) -> str | None:
    """First non-empty value among the names (Camunda's downloaded credential files use either CAMUNDA_* or ZEEBE_*)."""
    for n in names:
        if os.environ.get(n):
            return os.environ[n]
    return default


class Camunda:
    def __init__(self) -> None:
        load_env()
        base = env("CAMUNDA_REST_ADDRESS", "ZEEBE_REST_ADDRESS", default="http://localhost:8080").rstrip("/")
        base = base.replace(":443/", "/")
        if not base.endswith("/v2"):
            base += "/v2"
        self.base = base
        self.web = base[: -len("/v2")]
        self.saas = ".camunda.io" in base
        if self.saas:   # https://bru-2.zeebe.camunda.io/<cluster-id> -> https://bru-2.tasklist.camunda.io/<cluster-id>
            # works for both address styles Camunda hands out: <region>.zeebe.camunda.io and <region>.api.camunda.io
            self.tasklist = self.web.replace(".zeebe.", ".tasklist.").replace(".api.", ".tasklist.")
            self.operate = self.web.replace(".zeebe.", ".operate.").replace(".api.", ".operate.")
        else:
            self.tasklist, self.operate = f"{self.web}/tasklist", f"{self.web}/operate"
        self._token: str | None = None
        self._token_expiry = 0.0
        auth = None
        user, pw = os.environ.get("CAMUNDA_BASIC_AUTH_USERNAME"), os.environ.get("CAMUNDA_BASIC_AUTH_PASSWORD")
        if user and pw:
            auth = (user, pw)
        self.http = httpx.Client(base_url=base, auth=auth, timeout=httpx.Timeout(10.0, read=70.0))

    # ------------------------------------------------------------ plumbing
    def _headers(self) -> dict:
        cid = env("CAMUNDA_CLIENT_ID", "ZEEBE_CLIENT_ID")
        secret = env("CAMUNDA_CLIENT_SECRET", "ZEEBE_CLIENT_SECRET")
        if not (cid and secret):
            return {}
        if not self._token or time.time() > self._token_expiry - 60:
            url = env("CAMUNDA_OAUTH_URL", "ZEEBE_AUTHORIZATION_SERVER_URL", default="https://login.cloud.camunda.io/oauth/token")
            r = httpx.post(url, data={"grant_type": "client_credentials", "client_id": cid, "client_secret": secret,
                                      "audience": env("CAMUNDA_TOKEN_AUDIENCE", "ZEEBE_TOKEN_AUDIENCE", default="zeebe.camunda.io")})
            r.raise_for_status()
            data = r.json()
            self._token, self._token_expiry = data["access_token"], time.time() + data.get("expires_in", 300)
        return {"Authorization": f"Bearer {self._token}"}

    def _call(self, method: str, path: str, **kw):
        r = self.http.request(method, path, headers=self._headers(), **kw)
        if r.status_code >= 300:
            raise CamundaError(f"{method} {path} -> {r.status_code}: {r.text[:500]}")
        if r.status_code == 204 or not r.content:
            return None
        return r.json()

    # ------------------------------------------------------------ cluster / deploy
    def topology(self) -> dict:
        return self._call("GET", "/topology")

    def deploy(self, files: list[pathlib.Path]) -> list[dict]:
        parts = [("resources", (f.name, f.read_bytes(), "application/octet-stream")) for f in files]
        return self._call("POST", "/deployments", files=parts).get("deployments", [])

    def start_process(self, process_id: str, variables: dict) -> dict:
        return self._call("POST", "/process-instances", json={"processDefinitionId": process_id, "variables": variables})

    def cancel_process(self, key: str) -> None:
        self._call("POST", f"/process-instances/{key}/cancellation", json={})

    def search(self, what: str, filt: dict, limit: int = 100, sort: list | None = None) -> list[dict]:
        body = {"filter": filt, "page": {"limit": limit}}
        if sort:
            body["sort"] = sort
        return self._call("POST", f"/{what}/search", json=body).get("items", [])

    def instance_variables(self, process_instance_key: str) -> dict:
        items = self.search("variables", {"processInstanceKey": process_instance_key}, limit=500)
        out = {}
        for it in items:
            if it.get("scopeKey") != it.get("processInstanceKey"):
                continue
            try:
                out[it["name"]] = json.loads(it["value"])
            except (ValueError, TypeError):
                out[it["name"]] = it.get("value")
        return out

    def scope_variables(self, scope_key: str) -> dict:
        out = {}
        for it in self.search("variables", {"scopeKey": scope_key}, limit=100):
            try:
                out[it["name"]] = json.loads(it["value"])
            except (ValueError, TypeError):
                out[it["name"]] = it.get("value")
        return out

    def assign(self, user_task_key: str, assignee: str) -> None:
        self._call("POST", f"/user-tasks/{user_task_key}/assignment", json={"assignee": assignee, "allowOverride": False})

    # ------------------------------------------------------------ jobs
    def activate(self, job_type: str, worker: str, max_jobs: int = 5, timeout_ms: int = 20_000,
                 request_timeout_ms: int = 20_000) -> list[dict]:
        body = {"type": job_type, "worker": worker, "timeout": timeout_ms,
                "maxJobsToActivate": max_jobs, "requestTimeout": request_timeout_ms}
        return self._call("POST", "/jobs/activation", json=body).get("jobs", [])

    def complete(self, job_key: str, variables: dict) -> None:
        self._call("POST", f"/jobs/{job_key}/completion", json={"variables": variables})

    def throw_error(self, job_key: str, code: str, message: str, variables: dict | None = None) -> None:
        self._call("POST", f"/jobs/{job_key}/error",
                   json={"errorCode": code, "errorMessage": message, "variables": variables or {}})

    def fail(self, job_key: str, retries: int, message: str) -> None:
        self._call("POST", f"/jobs/{job_key}/failure",
                   json={"retries": retries, "errorMessage": message[:900], "retryBackOff": 5000})

    def publish_message(self, name: str, correlation_key: str, variables: dict) -> dict:
        return self._call("POST", "/messages/publication",
                          json={"name": name, "correlationKey": correlation_key, "timeToLive": 60_000,
                                "variables": variables})
