import os
import sys
from pathlib import Path

# Auto-activate .venv if running with system python where dependencies are not installed
_HERE = Path(__file__).resolve().parent
_VENV_PYTHON = _HERE.parent / ".venv" / "bin" / "python"
if not _VENV_PYTHON.exists():
    _VENV_PYTHON = _HERE / ".venv" / "bin" / "python"

try:
    import camunda_orchestration_sdk  # noqa: F401
except ImportError:
    if _VENV_PYTHON.exists() and sys.executable != str(_VENV_PYTHON):
        os.execv(str(_VENV_PYTHON), [str(_VENV_PYTHON), __file__] + sys.argv[1:])

# Ensure package directory is importable
_here = Path(__file__).resolve().parent
for _candidate in [_here, _here / "desd-marketplace-camunda"]:
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

import asyncio
import logging

from camunda_orchestration_sdk import CamundaAsyncClient
from dotenv import load_dotenv

from workers import register_workers


async def main() -> None:
    #read the cluster address & credentials (CAMUNDA_REST_ADDRESS, CAMUNDA_AUTH_STRATEGY, ...) from env / .env
    load_dotenv()
    os.environ.setdefault("CAMUNDA_REST_ADDRESS_EXACT", "true")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    #the async context manager closes the client when the program exits
    async with CamundaAsyncClient() as client:
        #register the job types and their handler functions from workers.py
        register_workers(client)
        print("Workers registered, waiting for camunda jobs...")
        #keep worker running so it can recieve and process jobs
        await client.run_workers()


if __name__ == "__main__":
    #start asyncio event loop when this file is run directly
    asyncio.run(main())
