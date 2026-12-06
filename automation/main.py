"""
Entry point for the BRFN Camunda 8 job workers.

Run from the repository root:   python automation/main.py
Credentials come from the environment (e.g. `source your-name-env.sh`) or from
automation/.env (copy automation/.env.example). Never commit either file.
"""
import asyncio
from pathlib import Path

from dotenv import load_dotenv

# Load automation/.env if it exists. Variables already exported in the shell win.
load_dotenv(Path(__file__).with_name(".env"))

from camunda_orchestration_sdk import CamundaAsyncClient  # noqa: E402

from workers import WORKERS, register_workers  # noqa: E402


async def main() -> None:
    # Reads the cluster address and OAuth credentials from the environment.
    # The async context manager closes the client when the program exits.
    async with CamundaAsyncClient() as client:
        register_workers(client)
        print(f"{len(WORKERS)} workers registered, waiting for Camunda jobs... (Ctrl+C to stop)")
        for job_type in WORKERS:
            print(f"  - {job_type}")
        # Keep running so the workers can receive and process jobs
        await client.run_workers()


if __name__ == "__main__":
    asyncio.run(main())