"""Paths and settings. Camunda connection settings (CAMUNDA_REST_ADDRESS, CAMUNDA_AUTH_STRATEGY, ...)
are read by the camunda-orchestration-sdk itself from the environment / .env."""
import os
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
DB_PATH = os.getenv("MARKETPLACE_DB", str(PROJECT / "data" / "marketplace.db"))

# Everything that has to be deployed together (forms and DMN before the processes that use them).
RESOURCE_DIRS = ("forms", "dmn", "bpmn")


def resource_files() -> list[Path]:
    files: list[Path] = []
    for folder, pattern in (("forms", "*.form"), ("dmn", "*.dmn"), ("bpmn", "*.bpmn")):
        files += sorted((PROJECT / folder).glob(pattern))
    return files
