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
NOTEBOOK = NOTEBOOK_DIR / "14_Final_Prioritization_Index.ipynb"
KERNEL_NAME = os.environ.get("NOTEBOOK_KERNEL", "python3")


def main() -> None:
    os.chdir(NOTEBOOK_DIR)
    print(f"EXECUTING {NOTEBOOK.name}", flush=True)
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    client = NotebookClient(
        notebook,
        timeout=1800,
        kernel_name=KERNEL_NAME,
        allow_errors=False,
        record_timing=True,
    )
    client.execute()
    nbformat.write(notebook, NOTEBOOK)
    print(f"COMPLETED {NOTEBOOK.name}", flush=True)


if __name__ == "__main__":
    main()

