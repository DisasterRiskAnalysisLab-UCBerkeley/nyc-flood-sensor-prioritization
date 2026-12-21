from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable

from portable_env import configure_geospatial_environment

configure_geospatial_environment()

import geopandas as gpd
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "01_Data" / "01_Input"
INTERMEDIATE = ROOT / "01_Data" / "02_Intermediate"
FINAL = ROOT / "01_Data" / "03_Final"
NORMALIZED = ROOT / "01_Data" / "04_Normalized"
COMMON_CACHE = INTERMEDIATE / "Common"

SCENARIOS = ("tidal", "surge_100y", "surge_500y", "storm_moderate", "storm_extreme")


def canonical_tract(values: pd.Series) -> pd.Series:
    """Return NYC borough-census-tract codes as seven-character strings."""
    return values.astype("string").str.replace(r"\.0$", "", regex=True).str.zfill(7)


def _explode_geometry(frame: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    frame = frame[["geometry"]].dropna(subset=["geometry"])
    frame = frame.loc[~frame.geometry.is_empty]
    return frame.explode(index_parts=False, ignore_index=True)


def _write_fgb(frame: gpd.GeoDataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_file(path, driver="FlatGeobuf")


def prepare_common_inputs(force: bool = False) -> dict[str, int]:
    """Prepare tract and hazard layers once in spatially indexed FlatGeobuf files."""
    COMMON_CACHE.mkdir(parents=True, exist_ok=True)
    targets = {name: COMMON_CACHE / f"{name}.fgb" for name in ("tracts", *SCENARIOS)}
    if not force and all(path.exists() for path in targets.values()):
        return {name: len(gpd.read_file(path, columns=[])) for name, path in targets.items()}

    tracts = gpd.read_file(INPUT / "Common" / "nyc_census_tracts_2020.geojson")
    tracts["boroct2020"] = canonical_tract(tracts["boroct2020"])
    tracts = tracts[["boroct2020", "boroname", "ntaname", "geometry"]]
    tracts = tracts.drop_duplicates("boroct2020").sort_values("boroct2020").reset_index(drop=True)
    if len(tracts) != 2325:
        raise ValueError(f"Expected 2,325 NYC census tracts; found {len(tracts):,}.")
    _write_fgb(tracts, targets["tracts"])

    coastal = gpd.read_file(INPUT / "Common" / "future_floodplain_2020s.geojson")
    coastal_100 = _explode_geometry(coastal.loc[coastal["fld_zone"].fillna("").str.strip() != ""])
    coastal_500 = _explode_geometry(coastal)
    _write_fgb(coastal_100, targets["surge_100y"])
    _write_fgb(coastal_500, targets["surge_500y"])

    moderate = gpd.read_file(INPUT / "Common" / "stormwater_moderate_current.geojson")
    moderate = moderate.loc[moderate["Flooding_Category"].isin([1, 2])]
    _write_fgb(_explode_geometry(moderate), targets["storm_moderate"])

    extreme_parts = [
        gpd.read_file(INPUT / "Common" / "stormwater_extreme_2080_cat1.geojson"),
        gpd.read_file(INPUT / "Common" / "stormwater_extreme_2080_cat2.geojson"),
    ]
    extreme = gpd.GeoDataFrame(pd.concat(extreme_parts, ignore_index=True), crs=extreme_parts[0].crs)
    _write_fgb(_explode_geometry(extreme), targets["storm_extreme"])

    tidal = gpd.read_file(
        INPUT / "Common" / "HighTide" / "future_high_tide_sea_level_rise.gdb",
        layer="future_high_tide_2050",
    ).to_crs(4326)
    _write_fgb(_explode_geometry(tidal), targets["tidal"])

    return {name: len(gpd.read_file(path, columns=[])) for name, path in targets.items()}


def load_tracts() -> gpd.GeoDataFrame:
    prepare_common_inputs()
    tracts = gpd.read_file(COMMON_CACHE / "tracts.fgb")
    tracts["boroct2020"] = canonical_tract(tracts["boroct2020"])
    return tracts.sort_values("boroct2020").reset_index(drop=True)


def load_population() -> pd.DataFrame:
    """Load ACS 2021 tract population and align it to the 2,325 project tracts."""
    path = INPUT / "Common" / "acs2021_tract_population.csv"
    population = pd.read_csv(path, dtype={"geoid": "string", "boroct2020": "string"})
    population["boroct2020"] = canonical_tract(population["boroct2020"])
    population["total_population"] = pd.to_numeric(population["total_population"], errors="raise")
    population = population[["boroct2020", "geoid", "total_population"]].drop_duplicates("boroct2020")
    base = pd.DataFrame({"boroct2020": load_tracts()["boroct2020"]})
    population = base.merge(population, on="boroct2020", how="left", validate="one_to_one")
    if population["total_population"].isna().any():
        missing = population.loc[population["total_population"].isna(), "boroct2020"].tolist()
        raise ValueError(f"ACS population is missing project tracts: {missing}")
    if (population["total_population"] < 0).any():
        raise ValueError("ACS population contains negative values.")
    return population


def allocate_services_by_population(
    points: gpd.GeoDataFrame,
    id_col: str,
    value_col: str,
    radius_m: float = 800.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Allocate point services among tract buffers in proportion to tract population.

    Only positive-population tracts participate. Each unique point can contribute its
    value once to each candidate tract, and its total value is conserved across the
    candidate tracts. EPSG:2263 is used with an exact metres-to-US-survey-feet
    conversion.
    """
    required = {id_col, value_col, "geometry"}
    missing = required.difference(points.columns)
    if missing:
        raise KeyError(f"Missing service columns: {sorted(missing)}")
    work = points.dropna(subset=[id_col, value_col, "geometry"]).copy()
    work = work.loc[~work.geometry.is_empty]
    work[value_col] = pd.to_numeric(work[value_col], errors="raise")
    if work[id_col].duplicated().any():
        raise ValueError(f"{id_col} must be unique before service allocation.")
    if (work[value_col] < 0).any():
        raise ValueError(f"{value_col} contains negative values.")

    population = load_population()
    eligible = population.loc[population["total_population"] > 0].copy()
    tracts = load_tracts()[["boroct2020", "geometry"]].merge(
        eligible[["boroct2020", "total_population"]], on="boroct2020", validate="one_to_one"
    )
    tracts = tracts.to_crs(2263)
    radius_us_ft = radius_m / 0.304800609601219
    tracts["geometry"] = tracts.geometry.buffer(radius_us_ft)

    joined = gpd.sjoin(
        work.to_crs(2263),
        tracts[["boroct2020", "total_population", "geometry"]],
        how="inner",
        predicate="within",
    ).drop(columns="index_right", errors="ignore")
    joined = joined.drop_duplicates([id_col, "boroct2020"])
    total_population = joined.groupby(id_col)["total_population"].transform("sum")
    if (total_population <= 0).any():
        raise ValueError("A service point was linked only to zero-population tracts.")
    joined["allocation_share"] = joined["total_population"] / total_population
    joined["allocated_value"] = joined[value_col] * joined["allocation_share"]

    allocation = (
        joined.groupby("boroct2020", as_index=False)["allocated_value"]
        .sum()
        .merge(population, on="boroct2020", how="right", validate="one_to_one")
    )
    allocation["allocated_value"] = allocation["allocated_value"].fillna(0.0)
    return allocation, joined


def load_hazard(name: str) -> gpd.GeoDataFrame:
    if name not in SCENARIOS:
        raise KeyError(f"Unknown hazard scenario: {name}")
    prepare_common_inputs()
    return gpd.read_file(COMMON_CACHE / f"{name}.fgb", columns=[])


def assign_points_to_tracts(points: gpd.GeoDataFrame, id_col: str) -> gpd.GeoDataFrame:
    """Attach one tract to each point and discard points outside NYC."""
    tracts = load_tracts()[["boroct2020", "geometry"]].to_crs(points.crs)
    joined = gpd.sjoin(points, tracts, how="inner", predicate="intersects")
    joined = joined.sort_values([id_col, "boroct2020"]).drop_duplicates(id_col, keep="first")
    return joined.drop(columns=["index_right"], errors="ignore")


def aggregate_exposure(
    features: gpd.GeoDataFrame,
    key_cols: Iterable[str],
    value_col: str | None = None,
    scenarios: Iterable[str] = SCENARIOS,
    predicate: str = "intersects",
) -> pd.DataFrame:
    """Aggregate unique exposed features to tracts for each hazard scenario."""
    key_cols = list(key_cols)
    if "boroct2020" not in features.columns:
        raise KeyError("features must contain boroct2020")
    base = pd.DataFrame({"boroct2020": load_tracts()["boroct2020"]})
    work = features.copy()
    work["boroct2020"] = canonical_tract(work["boroct2020"])
    if value_col is not None:
        work[value_col] = pd.to_numeric(work[value_col], errors="coerce").fillna(0.0)

    for scenario in scenarios:
        hazard = load_hazard(scenario).to_crs(work.crs)
        exposed = gpd.sjoin(work, hazard, how="inner", predicate=predicate)
        exposed = exposed.drop_duplicates(key_cols)
        if value_col is None:
            grouped = exposed.groupby("boroct2020", as_index=False).size().rename(columns={"size": f"raw_{scenario}"})
        else:
            grouped = (
                exposed.groupby("boroct2020", as_index=False)[value_col]
                .sum()
                .rename(columns={value_col: f"raw_{scenario}"})
            )
        base = base.merge(grouped, on="boroct2020", how="left")
        base[f"raw_{scenario}"] = base[f"raw_{scenario}"].fillna(0.0)
    return base


def attach_metric_geometry(table: pd.DataFrame) -> gpd.GeoDataFrame:
    table = table.copy()
    table["boroct2020"] = canonical_tract(table["boroct2020"])
    tracts = load_tracts()
    return tracts.merge(table, on="boroct2020", how="left", validate="one_to_one")


def write_metric(frame: gpd.GeoDataFrame, metric: str) -> dict[str, float]:
    """Validate and write a pre-normalization metric as GeoPackage and CSV."""
    FINAL.mkdir(parents=True, exist_ok=True)
    out = frame.copy().sort_values("boroct2020").reset_index(drop=True)
    if len(out) != 2325 or out["boroct2020"].nunique() != 2325:
        raise ValueError(f"{metric}: output must contain exactly 2,325 unique tracts.")
    numeric = [c for c in out.columns if c != "geometry" and pd.api.types.is_numeric_dtype(out[c])]
    values = out[numeric].to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError(f"{metric}: output contains non-finite numbers.")
    if (values < -1e-12).any():
        raise ValueError(f"{metric}: output contains negative numbers.")

    gpkg = FINAL / f"{metric}_pre_normalization.gpkg"
    csv = FINAL / f"{metric}_pre_normalization.csv"
    if gpkg.exists():
        gpkg.unlink()
    out.to_file(gpkg, layer=metric, driver="GPKG")
    pd.DataFrame(out.drop(columns="geometry")).to_csv(csv, index=False)
    total_col = f"{metric}_total"
    return {
        "tracts": float(len(out)),
        "nonzero_tracts": float((out[total_col] > 0).sum()) if total_col in out else float("nan"),
        "sum": float(out[total_col].sum()) if total_col in out else float("nan"),
        "max": float(out[total_col].max()) if total_col in out else float("nan"),
    }


def load_pre_normalized_metric(metric: str) -> gpd.GeoDataFrame:
    """Reload the published pre-normalization CSV and restore tract geometry.

    Normalization is intentionally based on the serialized project output rather
    than an in-memory calculation so that ties and ranks reproduce exactly from the
    files distributed with the repository.
    """
    path = FINAL / f"{metric}_pre_normalization.csv"
    if not path.exists():
        raise FileNotFoundError(f"{metric}: pre-normalization output does not exist: {path}")
    table = pd.read_csv(path, dtype={"boroct2020": "string"})
    table["boroct2020"] = canonical_tract(table["boroct2020"])
    if len(table) != 2325 or table["boroct2020"].nunique() != 2325:
        raise ValueError(f"{metric}: pre-normalization file must contain exactly 2,325 unique tracts.")
    geometry = load_tracts()[["boroct2020", "geometry"]]
    out = geometry.merge(table, on="boroct2020", how="left", validate="one_to_one")
    return gpd.GeoDataFrame(out, geometry="geometry", crs=geometry.crs)


def add_positive_percentile(frame: gpd.GeoDataFrame, metric: str) -> gpd.GeoDataFrame:
    """Normalize one completed metric using the project's legacy percentile rule.

    Zero totals remain zero. Positive totals are ranked only against other positive
    totals, in ascending order. Ties receive the largest percentile occupied by the
    tied group (equivalent to pandas ``rank(method="max", pct=True)``).
    """
    total_col = f"{metric}_total"
    percentile_col = f"{metric}_percentile"
    if total_col not in frame.columns:
        raise KeyError(f"{metric}: missing required field {total_col}.")

    out = frame.copy()
    out[total_col] = pd.to_numeric(out[total_col], errors="raise")
    totals = out[total_col].to_numpy(dtype=float)
    if not np.isfinite(totals).all():
        raise ValueError(f"{metric}: {total_col} contains non-finite values.")
    if (totals < 0).any():
        raise ValueError(f"{metric}: {total_col} contains negative values.")

    positive = out[total_col] > 0
    out[percentile_col] = 0.0
    if positive.any():
        out.loc[positive, percentile_col] = out.loc[positive, total_col].rank(
            method="max", ascending=True, pct=True
        )

    # Independently verify the defining empirical-CDF formula at every distinct
    # positive total. This catches changes to rank direction, denominator, or ties.
    if positive.any():
        positive_values = out.loc[positive, total_col]
        denominator = len(positive_values)
        expected_by_value = {
            value: float((positive_values <= value).sum() / denominator)
            for value in positive_values.unique()
        }
        expected = positive_values.map(expected_by_value).to_numpy(dtype=float)
        actual = out.loc[positive, percentile_col].to_numpy(dtype=float)
        np.testing.assert_allclose(actual, expected, rtol=0.0, atol=1e-15)

    if not out.loc[~positive, percentile_col].eq(0.0).all():
        raise AssertionError(f"{metric}: zero totals did not remain zero.")
    if positive.any() and not out.loc[positive, percentile_col].between(0.0, 1.0, inclusive="right").all():
        raise AssertionError(f"{metric}: positive percentiles must be in (0, 1].")
    if positive.any() and not np.isclose(out.loc[positive, percentile_col].max(), 1.0):
        raise AssertionError(f"{metric}: the largest positive total must map to 1.")
    return out


def add_conditional_percentile(
    frame: gpd.GeoDataFrame,
    metric: str,
    eligible: pd.Series,
    *,
    ascending: bool,
) -> gpd.GeoDataFrame:
    """Percentile-rank a documented subset while assigning excluded rows zero.

    ``ascending=True`` gives larger raw values larger percentiles. With
    ``ascending=False``, smaller raw values receive larger percentiles, which is
    appropriate for protective resources such as service availability. Ties use
    the largest occupied rank in either direction.
    """
    total_col = f"{metric}_total"
    percentile_col = f"{metric}_percentile"
    if total_col not in frame.columns:
        raise KeyError(f"{metric}: missing required field {total_col}.")
    if len(eligible) != len(frame):
        raise ValueError(f"{metric}: eligibility mask length does not match the metric rows.")

    out = frame.copy()
    out[total_col] = pd.to_numeric(out[total_col], errors="raise")
    totals = out[total_col].to_numpy(dtype=float)
    if not np.isfinite(totals).all():
        raise ValueError(f"{metric}: {total_col} contains non-finite values.")
    if (totals < 0).any():
        raise ValueError(f"{metric}: {total_col} contains negative values.")

    eligible = pd.Series(eligible, index=out.index, dtype=bool)
    if not eligible.any():
        raise ValueError(f"{metric}: normalization has no eligible rows.")
    out[percentile_col] = 0.0
    out.loc[eligible, percentile_col] = out.loc[eligible, total_col].rank(
        method="max", ascending=ascending, pct=True
    )

    eligible_values = out.loc[eligible, total_col]
    denominator = len(eligible_values)
    if ascending:
        expected_by_value = {
            value: float((eligible_values <= value).sum() / denominator)
            for value in eligible_values.unique()
        }
    else:
        expected_by_value = {
            value: float((eligible_values >= value).sum() / denominator)
            for value in eligible_values.unique()
        }
    expected = eligible_values.map(expected_by_value).to_numpy(dtype=float)
    actual = out.loc[eligible, percentile_col].to_numpy(dtype=float)
    np.testing.assert_allclose(actual, expected, rtol=0.0, atol=1e-15)

    if not out.loc[~eligible, percentile_col].eq(0.0).all():
        raise AssertionError(f"{metric}: excluded rows did not remain zero.")
    if not out.loc[eligible, percentile_col].between(0.0, 1.0, inclusive="right").all():
        raise AssertionError(f"{metric}: eligible percentiles must be in (0, 1].")
    if not np.isclose(out.loc[eligible, percentile_col].max(), 1.0):
        raise AssertionError(f"{metric}: the most vulnerable eligible value must map to 1.")
    return out


def write_normalized_metric(frame: gpd.GeoDataFrame, metric: str) -> dict[str, float]:
    """Validate and write a percentile-normalized metric as GeoPackage and CSV."""
    NORMALIZED.mkdir(parents=True, exist_ok=True)
    total_col = f"{metric}_total"
    percentile_col = f"{metric}_percentile"
    required = {"boroct2020", "geometry", total_col, percentile_col}
    missing = required.difference(frame.columns)
    if missing:
        raise KeyError(f"{metric}: normalized output is missing {sorted(missing)}.")

    out = frame.copy().sort_values("boroct2020").reset_index(drop=True)
    if len(out) != 2325 or out["boroct2020"].nunique() != 2325:
        raise ValueError(f"{metric}: normalized output must contain exactly 2,325 unique tracts.")
    values = out[[total_col, percentile_col]].to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError(f"{metric}: normalized output contains non-finite values.")
    if (out[total_col] < 0).any() or not out[percentile_col].between(0.0, 1.0).all():
        raise ValueError(f"{metric}: normalized output is outside its valid range.")

    gpkg = NORMALIZED / f"{metric}_normalized.gpkg"
    csv = NORMALIZED / f"{metric}_normalized.csv"
    if gpkg.exists():
        gpkg.unlink()
    out.to_file(gpkg, layer=metric, driver="GPKG")
    pd.DataFrame(out.drop(columns="geometry")).to_csv(csv, index=False)

    nonzero_percentiles = out.loc[out[percentile_col] > 0, percentile_col]
    return {
        "tracts": int(len(out)),
        "raw_zero_tracts": int((out[total_col] == 0).sum()),
        "raw_positive_tracts": int((out[total_col] > 0).sum()),
        "nonzero_percentile_tracts": int(len(nonzero_percentiles)),
        "unique_nonzero_percentiles": int(nonzero_percentiles.nunique()),
        "minimum_nonzero_percentile": float(nonzero_percentiles.min()) if len(nonzero_percentiles) else 0.0,
        "maximum_percentile": float(out[percentile_col].max()),
    }


def add_standard_components(table: pd.DataFrame, metric: str, include_tidal: bool = True) -> pd.DataFrame:
    """Apply the project's annual-probability weights without normalization."""
    out = table.copy()
    if include_tidal:
        out[f"{metric}_tidal"] = out["raw_tidal"]
    out[f"{metric}_surge"] = 0.008 * out["raw_surge_100y"] + 0.002 * out["raw_surge_500y"]
    out[f"{metric}_storm"] = 0.09 * out["raw_storm_moderate"] + 0.01 * out["raw_storm_extreme"]
    components = [f"{metric}_surge", f"{metric}_storm"]
    if include_tidal:
        components.insert(0, f"{metric}_tidal")
    out[f"{metric}_total"] = out[components].sum(axis=1)
    return out
