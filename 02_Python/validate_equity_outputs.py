from __future__ import annotations

import json
from pathlib import Path

from portable_env import configure_geospatial_environment

configure_geospatial_environment()

import geopandas as gpd
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
FINAL = ROOT / "01_Data" / "03_Final"
INPUT = ROOT / "01_Data" / "01_Input"
DIAGNOSTICS = ROOT / "03_Documentation" / "Diagnostics"


def main() -> None:
    report: dict[str, object] = {}
    for metric in ("E1", "E2", "E4", "E5", "E6"):
        csv = pd.read_csv(FINAL / f"{metric}_pre_normalization.csv", dtype={"boroct2020": "string"})
        geo = gpd.read_file(FINAL / f"{metric}_pre_normalization.gpkg", layer=metric)
        numeric = csv.select_dtypes(include=np.number).to_numpy(dtype=float)
        assert len(csv) == len(geo) == 2325
        assert csv["boroct2020"].nunique() == 2325
        assert not geo.geometry.isna().any() and not geo.geometry.is_empty.any()
        assert geo.crs.to_epsg() == 4326
        assert np.isfinite(numeric).all()
        assert (numeric >= -1e-12).all()
        total = csv[f"{metric}_total"]
        if metric in {"E2", "E4", "E6"}:
            assert ((csv["total_population"] == 0) & (total != 0)).sum() == 0
        report[metric] = {
            "tracts": len(csv),
            "nonzero_tracts": int(total.gt(0).sum()),
            "minimum": float(total.min()),
            "mean": float(total.mean()),
            "maximum": float(total.max()),
        }

    e1 = pd.read_csv(FINAL / "E1_pre_normalization.csv")
    assert int(e1["svi_source_missing"].sum()) == 98
    report["E1"]["source_missing_tracts"] = 98
    report["E1"]["source_missing_positive_population_tracts"] = int(
        (e1["svi_source_missing"].astype(bool) & e1["total_population"].gt(0)).sum()
    )

    exclusions = pd.read_csv(DIAGNOSTICS / "E2_school_bbl_exclusions.csv")
    outliers = exclusions[exclusions["exclusion_reason"] == "log-area modified z-score > 3.5"]
    assert len(outliers) > 0 and outliers["modified_z_log_area"].gt(3.5).all()
    e2 = pd.read_csv(FINAL / "E2_pre_normalization.csv")
    report["E2"]["allocated_school_floor_area_sqft"] = float(
        e2["school_floor_area_allocated"].sum()
    )
    report["E2"]["excluded_bbls"] = len(exclusions)
    report["E2"]["statistical_high_outlier_bbls"] = len(outliers)

    centers = pd.read_csv(INPUT / "E4" / "facdb_selected_human_services_26v1.csv")
    valid = (
        pd.to_numeric(centers["latitude"], errors="coerce").between(40.4, 41.0)
        & pd.to_numeric(centers["longitude"], errors="coerce").between(-74.4, -73.6)
    )
    valid_centers = centers.loc[valid, "uid"].nunique()
    e4 = pd.read_csv(FINAL / "E4_pre_normalization.csv")
    assert abs(e4["human_service_centers_allocated"].sum() - valid_centers) < 1e-9
    report["E4"]["valid_unique_centers"] = int(valid_centers)
    report["E4"]["invalid_coordinate_records"] = int((~valid).sum())

    e5 = pd.read_csv(FINAL / "E5_pre_normalization.csv")
    missing_e5 = e5["ejscreen_source_missing"].astype(bool)
    assert not (missing_e5 & e5["total_population"].gt(0)).any()
    report["E5"]["source_incomplete_zero_population_tracts"] = int(missing_e5.sum())

    e6 = pd.read_csv(FINAL / "E6_pre_normalization.csv")
    positive = e6["E6_total"].gt(0)
    assert (e6.loc[positive, "expected_annual_311_calls"] > e6.loc[positive, "annual_311_calls"]).all()
    report["E6"]["positive_reporting_deficit_tracts"] = int(positive.sum())
    report["E6"]["slope_calls_per_flooded_lot"] = float(
        e6["e6_regression_slope_calls_per_lot"].iloc[0]
    )

    path = DIAGNOSTICS / "equity_validation_summary.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print("wrote", path)


if __name__ == "__main__":
    main()
