import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Tests (including the integration test's in-process workers) use their own database.
os.environ.setdefault("MARKETPLACE_DB", str(Path(tempfile.mkdtemp()) / "test.db"))

from marketplace.common import JobContext  # noqa: E402
from marketplace.store import Store  # noqa: E402


@pytest.fixture
def store(tmp_path):
    s = Store(str(tmp_path / "unit.db"))
    s.seed(reset=True)
    return s


@pytest.fixture
def ctx_factory(store):
    def make(pik=2251799813685249, headers=None):
        return JobContext(store=store, process_instance_key=pik, bpmn_process_id="test",
                          element_id="test", job_type="test", headers=headers or {})
    return make
