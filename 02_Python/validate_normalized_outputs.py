from __future__ import annotations

from pathlib import Path

from portable_env import configure_geospatial_environment

configure_geospatial_environment()

import geopandas as gpd
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
PRE = ROOT / "01_Data" / "03_Final"
NORMALIZED = ROOT / "01_Data" / "04_Normalized"
REPORT = ROOT / "03_Documentation" / "NORMALIZATION_VALIDATION.csv"
METRICS = tuple(f"M{i}" for i in range(1, 8))


def validate_metric(metric: str, reference_ids: pd.Index | None) -> tuple[dict[str, float | int | str], pd.Index]:
    total_col = f"{metric}_total"
    percentile_col = f"{metric}_percentile"
    pre = pd.read_csv(PRE / f"{metric}_pre_normalization.csv", dtype={"boroct2020": "string"})
    normalized = pd.read_csv(NORMALIZED / f"{metric}_normalized.csv", dtype={"boroct2020": "string"})
    spatial = gpd.read_file(NORMALIZED / f"{metric}_normalized.gpkg", layer=metric)
    spatial["boroct2020"] = spatial["boroct2020"].astype("string").str.zfill(7)

    for name, frame in (("pre-normalization CSV", pre), ("normalized CSV", normalized), ("normalized GeoPackage", spatial)):
        if len(frame) != 2325 or frame["boroct2020"].nunique() != 2325:
            raise AssertionError(f"{metric}: {name} does not contain 2,325 unique tracts.")
        if frame["boroct2020"].isna().any():
            raise AssertionError(f"{metric}: {name} contains a missing tract identifier.")

    ids = pd.Index(normalized["boroct2020"].sort_values().array)
    if reference_ids is not None and not ids.equals(reference_ids):
        raise AssertionError(f"{metric}: tract universe differs from the other metrics.")

    shared_columns = list(pre.columns)
    left = pre.sort_values("boroct2020").reset_index(drop=True)
    right = normalized.sort_values("boroct2020").reset_index(drop=True)
    pd.testing.assert_frame_equal(
        left[shared_columns], right[shared_columns],
        check_exact=False, rtol=1e-15, atol=1e-12, check_dtype=False,
        obj=f"{metric} pre-normalization fields",
    )

    spatial_check = spatial.drop(columns="geometry").sort_values("boroct2020").reset_index(drop=True)
    pd.testing.assert_frame_equal(
        right[spatial_check.columns], spatial_check,
        check_exact=False, rtol=1e-15, atol=1e-12, check_dtype=False,
        obj=f"{metric} CSV/GeoPackage attributes",
    )

    totals = pd.to_numeric(right[total_col], errors="raise")
    percentiles = pd.to_numeric(right[percentile_col], errors="raise")
    if not np.isfinite(totals).all() or not np.isfinite(percentiles).all():
        raise AssertionError(f"{metric}: output contains a non-finite value.")
    if (totals < 0).any() or not percentiles.between(0.0, 1.0).all():
        raise AssertionError(f"{metric}: output is outside its valid range.")

    positive = totals > 0
    if not percentiles.loc[~positive].eq(0.0).all():
        raise AssertionError(f"{metric}: a zero total has a nonzero percentile.")
    expected = totals.loc[positive].rank(method="max", ascending=True, pct=True)
    np.testing.assert_allclose(
        percentiles.loc[positive].to_numpy(), expected.to_numpy(), rtol=0.0, atol=1e-15,
        err_msg=f"{metric}: percentile differs from the documented maximum-rank rule.",
    )

    grouped = right.loc[positive].groupby(total_col)[percentile_col]
    if len(grouped) and grouped.nunique().max() != 1:
        raise AssertionError(f"{metric}: equal positive totals received different percentiles.")
    tie_sizes = totals.loc[positive].value_counts()
    return {
        "metric": metric,
        "tracts": int(len(right)),
        "zero_tracts": int((~positive).sum()),
        "positive_tracts": int(positive.sum()),
        "unique_positive_totals": int(totals.loc[positive].nunique()),
        "tied_positive_value_groups": int((tie_sizes > 1).sum()),
        "largest_tie_group": int(tie_sizes.max()),
        "minimum_positive_percentile": float(percentiles.loc[positive].min()),
        "maximum_percentile": float(percentiles.max()),
        "pre_normalization_fields_unchanged": "yes",
        "csv_gpkg_attributes_match": "yes",
    }, ids


def main() -> None:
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
    print(f"\nValidated all normalized outputs; wrote {REPORT}")


if __name__ == "__main__":
    main()
