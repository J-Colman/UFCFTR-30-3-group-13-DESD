"""Consistency checks between the Camunda resources and workers.py (no cluster needed)."""
import json
import xml.etree.ElementTree as ET

from marketplace.config import PROJECT
from workers import WORKERS

NS = {"bpmn": "http://www.omg.org/spec/BPMN/20100524/MODEL", "zeebe": "http://camunda.org/schema/zeebe/1.0",
      "dmn": "https://www.omg.org/spec/DMN/20191111/MODEL/"}
BPMN = sorted((PROJECT / "bpmn").glob("*.bpmn"))
FORMS = {json.loads(f.read_text())["id"]: f for f in (PROJECT / "forms").glob("*.form")}


def _all(tag):
    return [e for f in BPMN for e in ET.parse(f).getroot().iter(f"{{{NS['zeebe']}}}{tag}")]


def _processes():
    return {p.get("id") for f in BPMN for p in ET.parse(f).getroot().findall("bpmn:process", NS)
            if p.get("isExecutable") == "true"}


def test_executable_processes():
    assert _processes() == {"process-f1-checkout", "Process_so5xmd2", "process-auth-customer"}


def test_called_process_exists():
    assert {e.get("processId") for e in _all("calledElement")} <= _processes()


def test_every_job_type_has_a_worker_and_vice_versa():
    types = {e.get("type") for e in _all("taskDefinition")}
    assert types == set(WORKERS), types ^ set(WORKERS)


def test_every_linked_form_exists():
    assert {e.get("formId") for e in _all("formDefinition")} <= set(FORMS)


def test_called_decision_exists():
    ids = {d.get("id") for f in (PROJECT / "dmn").glob("*.dmn")
           for d in ET.parse(f).getroot().findall("dmn:decision", NS)}
    assert {e.get("decisionId") for e in _all("calledDecision")} <= ids


def test_error_codes_thrown_by_workers_are_caught():
    caught = set()
    for f in BPMN:
        root = ET.parse(f).getroot()
        errors = {e.get("id"): e.get("errorCode") for e in root.findall("bpmn:error", NS)}
        caught |= {errors[d.get("errorRef")] for d in root.iter(f"{{{NS['bpmn']}}}errorEventDefinition")}
    assert {"AUTH_FAILED", "STOCK_UNAVAILABLE", "PAYMENT_SERVICE_UNAVAILABLE"} <= caught
