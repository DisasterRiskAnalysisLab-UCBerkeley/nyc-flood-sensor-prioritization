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
    "13_Residents_Flood_Exposure.ipynb",
    "08_E1_Social_Vulnerability.ipynb",
    "09_E2_Public_School_Access.ipynb",
    "10_E4_Human_Service_Access.ipynb",
    "11_E5_Environmental_Burden.ipynb",
    "12_E6_Flood_Underreporting.ipynb",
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
