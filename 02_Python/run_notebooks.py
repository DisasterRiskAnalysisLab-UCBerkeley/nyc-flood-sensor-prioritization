from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

os.environ.setdefault("PYTHONNOUSERSITE", "1")
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from portable_env import configure_geospatial_environment

configure_geospatial_environment()

import nbformat
from nbclient import NotebookClient


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK_DIR = ROOT / "02_Python"
KERNEL_NAME = os.environ.get("NOTEBOOK_KERNEL", "python3")
ORDER = [
    "00_Prepare_Common_Data.ipynb",
    "01_M1_Energy_Infrastructure.ipynb",
    "02_M2_Older_Residential_Units.ipynb",
    "03_M3_Traffic_AADT.ipynb",
    "04_M4_Flood_Reporting.ipynb",
    "05_M5_Subway_Ridership.ipynb",
    "06_M6_Green_Infrastructure.ipynb",
    "07_M7_Remediation_Sites.ipynb",
]


def main() -> None:
    os.chdir(NOTEBOOK_DIR)
    for filename in ORDER:
        path = NOTEBOOK_DIR / filename
        print(f"EXECUTING {filename}", flush=True)
        notebook = nbformat.read(path, as_version=4)
        client = NotebookClient(
            notebook,
            timeout=1800,
            kernel_name=KERNEL_NAME,
            allow_errors=False,
            record_timing=True,
        )
        client.execute()
        nbformat.write(notebook, path)
        print(f"COMPLETED {filename}", flush=True)


if __name__ == "__main__":
    main()
