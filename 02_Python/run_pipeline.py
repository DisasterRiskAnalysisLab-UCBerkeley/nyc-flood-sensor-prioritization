from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / "02_Python"

ANALYSIS_STEPS = (
    "check_environment.py",
    "build_notebooks.py",
    "run_notebooks.py",
    "validate_normalized_outputs.py",
    "build_equity_notebooks.py",
    "run_equity_notebooks.py",
    "validate_equity_outputs.py",
    "validate_equity_normalized_outputs.py",
    "build_final_notebook.py",
    "run_final_notebook.py",
    "validate_final_index.py",
)


def child_environment() -> dict[str, str]:
    environment = os.environ.copy()
    environment["NOTEBOOK_KERNEL"] = "python3"
    environment["PYTHONNOUSERSITE"] = "1"
    prefix = Path(sys.prefix)
    executable_dir = Path(sys.executable).parent
    candidates = (executable_dir, prefix / "Scripts", prefix / "Library" / "bin")
    paths = [str(path) for path in candidates if path.exists()]
    environment["PATH"] = os.pathsep.join(paths + [environment.get("PATH", "")])
    environment.setdefault("CONDA_PREFIX", str(prefix))
    return environment


def main() -> None:
    parser = argparse.ArgumentParser(description="Run and validate the complete project pipeline.")
    parser.add_argument(
        "--download",
        action="store_true",
        help="Refresh/obtain source inputs before running; existing inputs are otherwise reused.",
    )
    args = parser.parse_args()
    if args.download:
        # The equity manifest includes the generated M4 CSV, so equity acquisition
        # intentionally follows the validated use-case run rather than preceding it.
        steps = (
            "check_environment.py",
            "download_inputs.py",
            "download_m4_311.py",
            "build_notebooks.py",
            "run_notebooks.py",
            "validate_normalized_outputs.py",
            "download_equity_inputs.py",
            *ANALYSIS_STEPS[4:],
        )
    else:
        steps = ANALYSIS_STEPS
    environment = child_environment()
    for script in steps:
        print(f"\n=== {script} ===", flush=True)
        subprocess.run(
            [sys.executable, str(PYTHON / script)],
            cwd=ROOT,
            env=environment,
            check=True,
        )
    print("\nPipeline and all independent validations completed successfully.", flush=True)


if __name__ == "__main__":
    main()
