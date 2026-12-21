from __future__ import annotations

import argparse
import json
from pathlib import Path

from portable_env import configure_geospatial_environment

configure_geospatial_environment()

import geopandas as gpd
import numpy as np
import pandas as pd


OUTPUT_FOLDERS = (
    Path("01_Data/03_Final"),
    Path("01_Data/04_Normalized"),
    Path("01_Data/05_Prioritization"),
)
IDENTIFIERS = ("boroct2020", "BoroCT2020", "GEOID", "geoid")


def _sort(frame: pd.DataFrame) -> pd.DataFrame:
    identifier = next((name for name in IDENTIFIERS if name in frame.columns), None)
    if identifier is not None:
        return frame.sort_values(identifier, kind="stable").reset_index(drop=True)
    return frame.reset_index(drop=True)


def _compare_attributes(reference: pd.DataFrame, candidate: pd.DataFrame, label: str) -> dict:
    reference = _sort(reference)
    candidate = _sort(candidate)
    if list(reference.columns) != list(candidate.columns):
        raise AssertionError(f"{label}: column mismatch")
    if len(reference) != len(candidate):
        raise AssertionError(f"{label}: row-count mismatch ({len(reference)} != {len(candidate)})")

    numeric = list(reference.select_dtypes(include=[np.number, "bool"]).columns)
    text = [column for column in reference.columns if column not in numeric]
    maximum_difference = 0.0
    for column in numeric:
        left = pd.to_numeric(reference[column], errors="coerce").to_numpy(dtype=float)
        right = pd.to_numeric(candidate[column], errors="coerce").to_numpy(dtype=float)
        if not np.allclose(left, right, rtol=1e-12, atol=1e-12, equal_nan=True):
            difference = np.nanmax(np.abs(left - right))
            raise AssertionError(f"{label}: numeric mismatch in {column} (max abs diff {difference})")
        if len(left):
            finite = np.abs(left - right)[np.isfinite(left - right)]
            maximum_difference = max(maximum_difference, float(finite.max()) if len(finite) else 0.0)
    for column in text:
        left = reference[column].astype("string").fillna("<NA>")
        right = candidate[column].astype("string").fillna("<NA>")
        if not left.equals(right):
            raise AssertionError(f"{label}: text/identifier mismatch in {column}")
    return {
        "rows": len(reference),
        "columns": len(reference.columns),
        "numeric_columns": len(numeric),
        "maximum_absolute_numeric_difference": maximum_difference,
    }


def compare_csv(reference: Path, candidate: Path) -> dict:
    return _compare_attributes(pd.read_csv(reference), pd.read_csv(candidate), str(candidate))


def compare_gpkg(reference: Path, candidate: Path) -> dict:
    left = _sort(gpd.read_file(reference))
    right = _sort(gpd.read_file(candidate))
    if left.crs != right.crs:
        raise AssertionError(f"{candidate}: CRS mismatch ({left.crs} != {right.crs})")
    attributes = _compare_attributes(
        left.drop(columns="geometry"), right.drop(columns="geometry"), str(candidate)
    )
    if len(left) != len(right):
        raise AssertionError(f"{candidate}: geometry row-count mismatch")
    same_geometry = left.geometry.geom_equals(right.geometry)
    if not bool(same_geometry.all()):
        failures = int((~same_geometry).sum())
        raise AssertionError(f"{candidate}: {failures} geometries are not topologically equal")
    attributes["crs"] = str(left.crs)
    attributes["topologically_equal_geometries"] = len(left)
    return attributes


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare every published numerical and spatial output with a reference run."
    )
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--reference-label", default="reference run")
    parser.add_argument("--candidate-label", default="candidate run")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()

    expected = sorted(
        relative / path.name
        for relative in OUTPUT_FOLDERS
        for path in (args.reference / relative).glob("*")
        if path.suffix.lower() in {".csv", ".gpkg"}
    )
    actual = sorted(
        relative / path.name
        for relative in OUTPUT_FOLDERS
        for path in (args.candidate / relative).glob("*")
        if path.suffix.lower() in {".csv", ".gpkg"}
    )
    if expected != actual:
        missing = [str(path) for path in expected if path not in actual]
        extra = [str(path) for path in actual if path not in expected]
        raise AssertionError(f"Output inventory mismatch; missing={missing}, extra={extra}")

    files: dict[str, dict] = {}
    for relative in expected:
        reference = args.reference / relative
        candidate = args.candidate / relative
        files[str(relative)] = (
            compare_csv(reference, candidate)
            if relative.suffix.lower() == ".csv"
            else compare_gpkg(reference, candidate)
        )
        print(f"MATCH {relative}", flush=True)

    report = {
        "status": "pass",
        "reference": args.reference_label,
        "candidate": args.candidate_label,
        "files_compared": len(files),
        "files": files,
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"status": "pass", "files_compared": len(files)}, indent=2))


if __name__ == "__main__":
    main()
