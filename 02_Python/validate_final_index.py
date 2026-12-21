from __future__ import annotations

import json
from pathlib import Path

from portable_env import configure_geospatial_environment

configure_geospatial_environment()

import geopandas as gpd
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
NORMALIZED = ROOT / "01_Data" / "04_Normalized"
OUTPUT = ROOT / "01_Data" / "05_Prioritization"
DOCUMENTATION = ROOT / "03_Documentation"

M_WEIGHTS = {"M1": 0.184, "M2": 0.183, "M3": 0.182, "M4": 0.127, "M5": 0.116, "M6": 0.111, "M7": 0.097}
E_WEIGHTS = {"E1": 0.282, "E2": 0.244, "E4": 0.182, "E5": 0.147, "E6": 0.145}
GAMMA = 0.50


def canonical(values: pd.Series) -> pd.Series:
    return values.astype("string").str.replace(r"\.0$", "", regex=True).str.zfill(7)


def load_percentile(metric: str) -> pd.DataFrame:
    column = f"{metric}_percentile"
    frame = pd.read_csv(
        NORMALIZED / f"{metric}_normalized.csv",
        dtype={"boroct2020": "string"},
        usecols=["boroct2020", column],
    )
    frame["boroct2020"] = canonical(frame["boroct2020"])
    assert len(frame) == 2325 and frame["boroct2020"].is_unique
    assert frame[column].between(0.0, 1.0).all()
    return frame


def positive_max_rank(values: pd.Series) -> pd.Series:
    output = pd.Series(0.0, index=values.index, dtype="float64")
    positive = values.gt(0.0)
    output.loc[positive] = values.loc[positive].rank(method="max", pct=True)
    return output


def main() -> None:
    assert np.isclose(sum(M_WEIGHTS.values()), 1.0)
    assert np.isclose(sum(E_WEIGHTS.values()), 1.0)

    expected = load_percentile("M1")
    for metric in ["M2", "M3", "M4", "M5", "M6", "M7", "E1", "E2", "E4", "E5", "E6", "Residents"]:
        expected = expected.merge(load_percentile(metric), on="boroct2020", validate="one_to_one")
    expected = expected.sort_values("boroct2020").reset_index(drop=True)

    for metric, weight in M_WEIGHTS.items():
        expected[f"{metric}_weighted"] = expected[f"{metric}_percentile"] * weight
    expected["Va_weighted"] = expected[[f"{m}_weighted" for m in M_WEIGHTS]].sum(axis=1)
    for metric, weight in E_WEIGHTS.items():
        expected[f"{metric}_resident_adjusted"] = expected[f"{metric}_percentile"] * expected["Residents_percentile"]
        expected[f"{metric}_weighted"] = expected[f"{metric}_resident_adjusted"] * weight
    expected["equity_vulnerability_composite"] = sum(
        expected[f"{metric}_percentile"] * weight for metric, weight in E_WEIGHTS.items()
    )
    expected["Vb_weighted"] = expected[[f"{m}_weighted" for m in E_WEIGHTS]].sum(axis=1)
    expected["Va_percentile"] = positive_max_rank(expected["Va_weighted"])
    expected["Vb_percentile"] = positive_max_rank(expected["Vb_weighted"])
    expected["Final_Index_combined"] = GAMMA * expected["Va_percentile"] + (1.0 - GAMMA) * expected["Vb_percentile"]
    expected["Final_Index"] = positive_max_rank(expected["Final_Index_combined"])
    expected["priority_rank"] = expected["Final_Index"].rank(method="min", ascending=False).astype("int64")
    ordered = expected.sort_values(["Final_Index", "boroct2020"], ascending=[False, True], kind="mergesort")
    order_map = pd.Series(np.arange(1, 2326), index=ordered["boroct2020"].array)
    expected["priority_order"] = expected["boroct2020"].map(order_map).astype("int64")

    csv = pd.read_csv(OUTPUT / "final_prioritization_index.csv", dtype={"boroct2020": "string"})
    gpkg = gpd.read_file(OUTPUT / "final_prioritization_index.gpkg", layer="prioritization")
    top100 = pd.read_csv(OUTPUT / "final_prioritization_top100.csv", dtype={"boroct2020": "string"})
    for frame in (csv, gpkg, top100):
        frame["boroct2020"] = canonical(frame["boroct2020"])

    assert len(csv) == len(gpkg) == 2325
    assert csv["boroct2020"].is_unique and gpkg["boroct2020"].is_unique
    assert set(csv["boroct2020"]) == set(expected["boroct2020"])
    assert gpkg.crs is not None and gpkg.geometry.notna().all() and (~gpkg.geometry.is_empty).all()
    assert len(top100) == 100 and top100["priority_order"].tolist() == list(range(1, 101))

    actual = csv.sort_values("boroct2020").reset_index(drop=True)
    spatial = gpkg.drop(columns="geometry").sort_values("boroct2020").reset_index(drop=True)
    assert list(actual.columns) == list(spatial.columns)
    for column in actual.columns:
        if column == "boroct2020" or not pd.api.types.is_numeric_dtype(actual[column]):
            assert actual[column].fillna("").astype(str).equals(spatial[column].fillna("").astype(str))
        else:
            np.testing.assert_allclose(actual[column], spatial[column], rtol=0.0, atol=1e-12)

    checked_columns = [
        *[f"{m}_percentile" for m in [*M_WEIGHTS, *E_WEIGHTS, "Residents"]],
        *[f"{m}_weighted" for m in M_WEIGHTS],
        "Va_weighted",
        *[f"{m}_resident_adjusted" for m in E_WEIGHTS],
        *[f"{m}_weighted" for m in E_WEIGHTS],
        "equity_vulnerability_composite", "Vb_weighted", "Va_percentile", "Vb_percentile",
        "Final_Index_combined", "Final_Index",
    ]
    for column in checked_columns:
        np.testing.assert_allclose(actual[column], expected[column], rtol=0.0, atol=1e-12, err_msg=column)
    assert actual["priority_rank"].astype(int).equals(expected["priority_rank"])
    assert actual["priority_order"].astype(int).equals(expected["priority_order"])

    np.testing.assert_allclose(
        actual["Vb_weighted"],
        actual["equity_vulnerability_composite"] * actual["Residents_percentile"],
        rtol=0.0, atol=1e-12,
    )
    np.testing.assert_allclose(
        actual["Final_Index_combined"],
        0.5 * actual["Va_percentile"] + 0.5 * actual["Vb_percentile"],
        rtol=0.0, atol=1e-12,
    )
    np.testing.assert_allclose(
        actual["Final_Index"],
        positive_max_rank(actual["Final_Index_combined"]),
        rtol=0.0, atol=1e-12,
    )
    assert actual["Final_Index"].between(0.0, 1.0).all()
    assert np.isfinite(actual.select_dtypes(include="number").to_numpy()).all()

    ranked = actual.sort_values("priority_order")
    assert ranked["Final_Index"].is_monotonic_decreasing
    tie_sizes = actual["Final_Index"].value_counts()
    summary = {
        "status": "passed",
        "tracts": int(len(actual)),
        "use_case_weight_sum": float(sum(M_WEIGHTS.values())),
        "equity_weight_sum": float(sum(E_WEIGHTS.values())),
        "gamma": GAMMA,
        "positive_Va_tracts": int(actual["Va_weighted"].gt(0).sum()),
        "positive_Vb_tracts": int(actual["Vb_weighted"].gt(0).sum()),
        "positive_final_index_tracts": int(actual["Final_Index"].gt(0).sum()),
        "maximum_final_index_combined": float(actual["Final_Index_combined"].max()),
        "maximum_final_index": float(actual["Final_Index"].max()),
        "minimum_positive_final_index": float(actual.loc[actual["Final_Index"].gt(0), "Final_Index"].min()),
        "mean_final_index_combined": float(actual["Final_Index_combined"].mean()),
        "mean_final_index": float(actual["Final_Index"].mean()),
        "unique_final_index_values": int(actual["Final_Index"].nunique()),
        "tied_final_index_value_groups": int((tie_sizes > 1).sum()),
        "largest_final_index_tie": int(tie_sizes.max()),
        "Va_Vb_percentile_pearson_correlation": float(actual["Va_percentile"].corr(actual["Vb_percentile"])),
        "csv_gpkg_attributes_match": True,
        "top100_matches_full_output": bool(
            top100["boroct2020"].tolist() == ranked.head(100)["boroct2020"].tolist()
        ),
    }
    assert summary["top100_matches_full_output"]
    report = DOCUMENTATION / "FINAL_INDEX_VALIDATION.json"
    report.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    ranked.head(20)[[
        "priority_order", "priority_rank", "boroct2020", "boroname", "ntaname",
        "Va_percentile", "Vb_percentile", "Final_Index_combined", "Final_Index",
    ]].to_csv(DOCUMENTATION / "FINAL_INDEX_TOP20.csv", index=False)
    print(json.dumps(summary, indent=2))
    print(f"Validated final prioritization index; wrote {report}")


if __name__ == "__main__":
    main()

