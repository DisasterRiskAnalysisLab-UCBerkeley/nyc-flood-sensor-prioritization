from __future__ import annotations

import json
import os
from pathlib import Path

from portable_env import configure_geospatial_environment

configure_geospatial_environment()

import geopandas as gpd
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
PRE = ROOT / "01_Data" / "03_Final"
NORMALIZED = ROOT / "01_Data" / "04_Normalized"
REPORT = ROOT / "03_Documentation" / "EQUITY_NORMALIZATION_VALIDATION.csv"
LEGACY_REPORT = ROOT / "03_Documentation" / "Diagnostics" / "Residents_legacy_comparison.json"
LEGACY_RESIDENTS = Path(os.environ["LEGACY_RESIDENTS_PATH"]) if os.environ.get("LEGACY_RESIDENTS_PATH") else None
METRICS = ("Residents", "E1", "E2", "E4", "E5", "E6")


def eligibility(frame: pd.DataFrame, metric: str) -> tuple[pd.Series, bool]:
    if metric == "Residents":
        return frame["Residents_total"].gt(0), True
    if metric == "E1":
        return ~frame["svi_source_missing"].astype(bool), True
    if metric in {"E2", "E4"}:
        return frame["total_population"].gt(0), False
    if metric == "E5":
        return ~frame["ejscreen_source_missing"].astype(bool), True
    if metric == "E6":
        return frame["E6_total"].gt(0), True
    raise KeyError(metric)


def validate_metric(metric: str, reference_ids: pd.Index | None) -> tuple[dict[str, float | int | str], pd.Index]:
    total_col = f"{metric}_total"
    percentile_col = f"{metric}_percentile"
    pre = pd.read_csv(PRE / f"{metric}_pre_normalization.csv", dtype={"boroct2020": "string"})
    normalized = pd.read_csv(NORMALIZED / f"{metric}_normalized.csv", dtype={"boroct2020": "string"})
    spatial = gpd.read_file(NORMALIZED / f"{metric}_normalized.gpkg", layer=metric)
    spatial["boroct2020"] = spatial["boroct2020"].astype("string").str.zfill(7)

    for label, frame in (("pre-normalization CSV", pre), ("normalized CSV", normalized), ("normalized GeoPackage", spatial)):
        if len(frame) != 2325 or frame["boroct2020"].nunique() != 2325:
            raise AssertionError(f"{metric}: {label} must contain 2,325 unique tracts.")
        if frame["boroct2020"].isna().any():
            raise AssertionError(f"{metric}: {label} contains a missing tract identifier.")

    ids = pd.Index(normalized["boroct2020"].sort_values().array)
    if reference_ids is not None and not ids.equals(reference_ids):
        raise AssertionError(f"{metric}: tract universe differs from the other normalized metrics.")

    left = pre.sort_values("boroct2020").reset_index(drop=True)
    right = normalized.sort_values("boroct2020").reset_index(drop=True)
    pd.testing.assert_frame_equal(
        left[pre.columns], right[pre.columns],
        check_exact=False, rtol=1e-15, atol=1e-12, check_dtype=False,
        obj=f"{metric} pre-normalization fields",
    )
    spatial_attributes = spatial.drop(columns="geometry").sort_values("boroct2020").reset_index(drop=True)
    pd.testing.assert_frame_equal(
        right[spatial_attributes.columns], spatial_attributes,
        check_exact=False, rtol=1e-15, atol=1e-12, check_dtype=False,
        obj=f"{metric} normalized CSV/GeoPackage attributes",
    )

    totals = pd.to_numeric(left[total_col], errors="raise")
    percentiles = pd.to_numeric(right[percentile_col], errors="raise")
    if not np.isfinite(totals).all() or not np.isfinite(percentiles).all():
        raise AssertionError(f"{metric}: non-finite total or percentile.")
    if (totals < 0).any() or not percentiles.between(0.0, 1.0).all():
        raise AssertionError(f"{metric}: total or percentile outside its valid range.")

    eligible, ascending = eligibility(left, metric)
    if not percentiles.loc[~eligible].eq(0.0).all():
        raise AssertionError(f"{metric}: an excluded row has a nonzero percentile.")
    expected = totals.loc[eligible].rank(method="max", ascending=ascending, pct=True)
    np.testing.assert_allclose(
        percentiles.loc[eligible].to_numpy(), expected.to_numpy(),
        rtol=0.0, atol=1e-15,
        err_msg=f"{metric}: percentile differs from its documented ranking rule.",
    )
    tie_check = pd.DataFrame({
        total_col: totals.loc[eligible].to_numpy(),
        percentile_col: percentiles.loc[eligible].to_numpy(),
    })
    if tie_check.groupby(total_col)[percentile_col].nunique().max() != 1:
        raise AssertionError(f"{metric}: an eligible tied value has different percentiles.")

    tie_sizes = totals.loc[eligible].value_counts()
    return {
        "metric": metric,
        "tracts": int(len(right)),
        "eligible_tracts": int(eligible.sum()),
        "excluded_to_zero": int((~eligible).sum()),
        "unique_eligible_totals": int(totals.loc[eligible].nunique()),
        "tied_eligible_value_groups": int((tie_sizes > 1).sum()),
        "largest_tie_group": int(tie_sizes.max()),
        "minimum_nonzero_percentile": float(percentiles.loc[eligible].min()),
        "maximum_percentile": float(percentiles.max()),
        "tracts_at_one": int(percentiles.eq(1.0).sum()),
        "pre_normalization_fields_unchanged": "yes",
        "csv_gpkg_attributes_match": "yes",
    }, ids


def validate_resident_components() -> None:
    residents = pd.read_csv(PRE / "Residents_pre_normalization.csv", dtype={"boroct2020": "string"})
    expected_surge = 0.008 * residents["raw_surge_100y"] + 0.002 * residents["raw_surge_500y"]
    expected_storm = 0.09 * residents["raw_storm_moderate"] + 0.01 * residents["raw_storm_extreme"]
    expected_total = residents["raw_tidal"] + expected_surge + expected_storm
    np.testing.assert_allclose(residents["Residents_tidal"], residents["raw_tidal"], rtol=0.0, atol=1e-12)
    np.testing.assert_allclose(residents["Residents_surge"], expected_surge, rtol=1e-15, atol=1e-12)
    np.testing.assert_allclose(residents["Residents_storm"], expected_storm, rtol=1e-15, atol=1e-12)
    np.testing.assert_allclose(residents["Residents_total"], expected_total, rtol=1e-15, atol=1e-12)

    population = pd.read_csv(
        ROOT / "01_Data" / "01_Input" / "Common" / "acs2021_tract_population.csv",
        dtype={"boroct2020": "string"},
    )[["boroct2020", "total_population"]]
    checked = residents.merge(population, on="boroct2020", validate="one_to_one")
    for scenario in ("raw_tidal", "raw_surge_100y", "raw_surge_500y", "raw_storm_moderate", "raw_storm_extreme"):
        if (checked[scenario] > checked["total_population"] + 1e-8).any():
            raise AssertionError(f"Residents: {scenario} exceeds total tract population.")


def compare_legacy_residents() -> None:
    if LEGACY_RESIDENTS is None or not LEGACY_RESIDENTS.exists():
        return
    current = pd.read_csv(PRE / "Residents_pre_normalization.csv", dtype={"boroct2020": "string"})
    legacy = gpd.read_file(LEGACY_RESIDENTS)[["boroct2020", "Res_total"]]
    legacy["boroct2020"] = (
        legacy["boroct2020"].astype("string").str.replace(r"\.0$", "", regex=True).str.zfill(7)
    )
    comparison = current[["boroct2020", "Residents_total"]].merge(
        legacy, on="boroct2020", how="inner", validate="one_to_one"
    )
    current_rank = comparison["Residents_total"].rank(method="average")
    legacy_rank = comparison["Res_total"].rank(method="average")
    current_top = set(comparison.nlargest(100, "Residents_total")["boroct2020"])
    legacy_top = set(comparison.nlargest(100, "Res_total")["boroct2020"])
    summary = {
        "purpose": "diagnostic comparison only; archived legacy residents are not an input",
        "matched_tracts": int(len(comparison)),
        "current_positive_tracts": int(comparison["Residents_total"].gt(0).sum()),
        "legacy_positive_tracts": int(comparison["Res_total"].gt(0).sum()),
        "pearson_total_correlation": float(comparison["Residents_total"].corr(comparison["Res_total"])),
        "spearman_rank_correlation": float(current_rank.corr(legacy_rank)),
        "top_100_overlap": int(len(current_top & legacy_top)),
        "current_total_sum": float(comparison["Residents_total"].sum()),
        "legacy_total_sum": float(comparison["Res_total"].sum()),
        "current_maximum": float(comparison["Residents_total"].max()),
        "legacy_maximum": float(comparison["Res_total"].max()),
    }
    LEGACY_REPORT.parent.mkdir(parents=True, exist_ok=True)
    LEGACY_REPORT.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("\nArchived resident diagnostic:")
    print(json.dumps(summary, indent=2))


def main() -> None:
    validate_resident_components()
    records: list[dict[str, float | int | str]] = []
    reference_ids: pd.Index | None = None
    for metric in METRICS:
        record, ids = validate_metric(metric, reference_ids)
        reference_ids = ids if reference_ids is None else reference_ids
        records.append(record)
    report = pd.DataFrame(records)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    report.to_csv(REPORT, index=False)
    print(report.to_string(index=False))
    compare_legacy_residents()
    print(f"\nValidated residents and normalized equity outputs; wrote {REPORT}")


if __name__ == "__main__":
    main()
