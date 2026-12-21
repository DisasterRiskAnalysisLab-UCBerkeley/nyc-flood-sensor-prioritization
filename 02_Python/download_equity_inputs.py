from __future__ import annotations

import argparse
import hashlib
import tempfile
from pathlib import Path

from portable_env import configure_geospatial_environment

configure_geospatial_environment()

import geopandas as gpd
import pandas as pd
import requests

from download_inputs import HEADERS, fetch


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "01_Data" / "01_Input"
INFO = ROOT / "01_Data" / "00_Data_info"
COUNTIES = {
    "005": "2",  # Bronx
    "047": "3",  # Kings / Brooklyn
    "061": "1",  # New York / Manhattan
    "081": "4",  # Queens
    "085": "5",  # Richmond / Staten Island
}
EJSCREEN_FIELDS = [
    "id", "state_name", "st_abbrev", "cnty_name", "acstotpop",
    "pm25", "ozone", "dslpm", "cancer", "resp", "ptraf", "pre1960pct",
    "pnpl", "prmp", "ptsdf", "ust", "pwdis",
    "p_pm25", "p_ozone", "p_dslpm", "p_cancer", "p_resp", "p_ptraf",
    "p_ldpnt", "p_pnpl", "p_prmp", "p_ptsdf", "p_ust", "p_pwdis",
]


def download_acs_population(force: bool) -> Path:
    destination = INPUT / "Common" / "acs2021_tract_population.csv"
    if destination.exists() and destination.stat().st_size > 0 and not force:
        print("exists", destination)
        return destination
    source_url = (
        "https://www2.census.gov/programs-surveys/acs/summary_file/2021/"
        "table-based-SF/data/5YRData/acsdt5y2021-b01003.dat"
    )
    with tempfile.TemporaryDirectory(prefix="acs2021-") as temp:
        source = Path(temp) / "acsdt5y2021-b01003.dat"
        fetch(source_url, source, force=True)
        raw = pd.read_csv(source, sep="|", dtype={"GEO_ID": "string"})
    raw["geoid"] = raw["GEO_ID"].str.removeprefix("1400000US")
    raw = raw.loc[
        raw["GEO_ID"].str.startswith("1400000US36", na=False)
        & raw["geoid"].str.slice(2, 5).isin(COUNTIES)
        & (raw["geoid"].str.len() == 11)
    ].copy()
    raw["boroct2020"] = (
        raw["geoid"].str.slice(2, 5).map(COUNTIES) + raw["geoid"].str.slice(5, 11)
    )
    frame = raw.rename(columns={"B01003_E001": "total_population"})[
        ["geoid", "boroct2020", "total_population"]
    ].sort_values("geoid")
    frame["acs_variable"] = "B01003_001E"
    frame["acs_vintage"] = "2021 ACS 5-year"
    project_tracts = gpd.read_file(INPUT / "Common" / "nyc_census_tracts_2020.geojson")
    target_ids = set(project_tracts["boroct2020"].astype("string").str.zfill(7))
    excluded = frame.loc[~frame["boroct2020"].isin(target_ids), "boroct2020"].tolist()
    frame = frame.loc[frame["boroct2020"].isin(target_ids)].copy()
    if excluded:
        print("ACS tracts outside the official project geography:", excluded)
    if len(frame) != 2325 or frame["geoid"].nunique() != 2325:
        raise ValueError(f"Expected 2,325 ACS NYC tracts; found {len(frame):,} rows.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(destination, index=False)
    print("downloaded", destination, len(frame), "rows")
    return destination


def download_census_block_population(force: bool) -> Path:
    """Retrieve compact 2020 Census block population and official internal points."""
    destination = INPUT / "Common" / "census_blocks_2020_nyc_population.csv"
    if destination.exists() and destination.stat().st_size > 0 and not force:
        print("exists", destination)
        return destination

    service = (
        "https://services.arcgis.com/P3ePLMYs2RVChkJx/ArcGIS/rest/services/"
        "New_York_Census_2020_Redistricting_Blocks/FeatureServer/0/query"
    )
    county_names = {
        "005": "Bronx County",
        "047": "Kings County",
        "061": "New York County",
        "081": "Queens County",
        "085": "Richmond County",
    }
    where = "County_Name IN (" + ",".join(f"'{name}'" for name in county_names.values()) + ")"
    population_records: list[dict[str, object]] = []
    offset = 0
    while True:
        params = {
            "where": where,
            "outFields": "OBJECTID,GEOID,County_Name,P0010001",
            "returnGeometry": "false",
            "orderByFields": "OBJECTID",
            "resultOffset": offset,
            "resultRecordCount": 2000,
            "f": "json",
        }
        response = requests.get(service, params=params, headers=HEADERS, timeout=300)
        response.raise_for_status()
        payload = response.json()
        if "error" in payload:
            raise RuntimeError(payload["error"])
        features = payload.get("features", [])
        population_records.extend(feature["attributes"] for feature in features)
        offset += len(features)
        if not features or not payload.get("exceededTransferLimit", False):
            break
    population = pd.DataFrame(population_records).rename(
        columns={"GEOID": "block_geoid", "P0010001": "decennial_population_2020"}
    )
    population["block_geoid"] = population["block_geoid"].astype("string").str.zfill(15)
    population["decennial_population_2020"] = pd.to_numeric(
        population["decennial_population_2020"], errors="raise"
    )
    if len(population) != 37984 or population["block_geoid"].nunique() != len(population):
        raise ValueError(f"Expected 37,984 unique NYC-county blocks; found {len(population):,}.")

    point_frames: list[pd.DataFrame] = []
    with tempfile.TemporaryDirectory(prefix="nyc-census-blocks-") as temp:
        temp_dir = Path(temp)
        for county in county_names:
            url = (
                "https://www2.census.gov/geo/tiger/TIGER2020PL/LAYER/TABBLOCK/2020/"
                f"tl_2020_36{county}_tabblock20.zip"
            )
            archive = temp_dir / f"tl_2020_36{county}_tabblock20.zip"
            fetch(url, archive, force=True)
            blocks = gpd.read_file(
                archive,
                columns=["GEOID20", "COUNTYFP20", "TRACTCE20", "INTPTLAT20", "INTPTLON20"],
            )
            points = pd.DataFrame(
                {
                    "block_geoid": blocks["GEOID20"].astype("string").str.zfill(15),
                    "county_fips": blocks["COUNTYFP20"].astype("string").str.zfill(3),
                    "tract_code": blocks["TRACTCE20"].astype("string").str.zfill(6),
                    "latitude": pd.to_numeric(blocks["INTPTLAT20"], errors="raise"),
                    "longitude": pd.to_numeric(blocks["INTPTLON20"], errors="raise"),
                }
            )
            point_frames.append(points)
    points = pd.concat(point_frames, ignore_index=True)
    if points["block_geoid"].duplicated().any():
        raise ValueError("TIGER block internal points contain duplicate GEOIDs.")

    combined = population.merge(points, on="block_geoid", how="inner", validate="one_to_one")
    combined["boroct2020"] = combined["county_fips"].map(COUNTIES) + combined["tract_code"]
    project_tracts = gpd.read_file(INPUT / "Common" / "nyc_census_tracts_2020.geojson")
    target_ids = set(project_tracts["boroct2020"].astype("string").str.zfill(7))
    combined = combined.loc[combined["boroct2020"].isin(target_ids)].copy()
    combined = combined[
        [
            "block_geoid", "boroct2020", "county_fips", "County_Name",
            "decennial_population_2020", "latitude", "longitude",
        ]
    ].sort_values("block_geoid")
    if combined.empty or combined["block_geoid"].duplicated().any():
        raise ValueError("No unique project blocks remained after geography filtering.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    combined.to_csv(destination, index=False)
    print(
        "downloaded", destination, len(combined), "blocks;",
        int(combined["decennial_population_2020"].sum()), "2020 residents",
    )
    return destination


def download_facdb(force: bool) -> tuple[Path, Path]:
    endpoint = "https://data.cityofnewyork.us/resource/ji82-xba5.csv"
    fields = (
        "uid,facname,facdomain,facgroup,facsubgrp,factype,bbl,latitude,longitude,datasource"
    )
    e2_path = INPUT / "E2" / "facdb_public_k12_schools_26v1.csv"
    e2_where = (
        "facsubgrp='PUBLIC K-12 SCHOOLS' OR "
        "(facsubgrp='PUBLIC AND PRIVATE SPECIAL EDUCATION SCHOOLS' "
        "AND factype like '%PUBLIC%')"
    )
    fetch(
        endpoint,
        e2_path,
        force=force,
        params={"$select": fields, "$where": e2_where, "$limit": 5000},
    )

    e4_path = INPUT / "E4" / "facdb_selected_human_services_26v1.csv"
    e4_where = (
        "facsubgrp in('COMMUNITY CENTERS AND COMMUNITY PROGRAMS',"
        "'WORKFORCE DEVELOPMENT','SENIOR SERVICES')"
    )
    fetch(
        endpoint,
        e4_path,
        force=force,
        params={"$select": fields, "$where": e4_where, "$limit": 5000},
    )
    return e2_path, e4_path


def download_ejscreen(force: bool) -> Path:
    destination = INPUT / "E5" / "ejscreen_2023_nyc_tracts.geojson"
    if destination.exists() and destination.stat().st_size > 0 and not force:
        print("exists", destination)
        return destination
    endpoint = (
        "https://arcgis.netl.doe.gov/server/rest/services/Hosted/"
        "CCS_EJ_SJ_Data/FeatureServer/36/query"
    )
    frames: list[gpd.GeoDataFrame] = []
    for county in ("Bronx", "Kings", "New York", "Queens", "Richmond"):
        params = {
            "where": f"st_abbrev='NY' AND cnty_name='{county}'",
            "outFields": ",".join(EJSCREEN_FIELDS),
            "returnGeometry": "true",
            "outSR": 4326,
            "geometryPrecision": 6,
            "f": "geojson",
        }
        response = requests.get(endpoint, params=params, headers=HEADERS, timeout=300)
        response.raise_for_status()
        payload = response.json()
        if "error" in payload:
            raise RuntimeError(payload["error"])
        frame = gpd.GeoDataFrame.from_features(payload["features"], crs=4326)
        if frame.empty:
            raise ValueError(f"EJSCREEN returned no features for {county} County.")
        frames.append(frame)
    combined = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=4326)
    combined["id"] = combined["id"].astype("string").str.zfill(11)
    combined = combined.drop_duplicates("id").sort_values("id")
    destination.parent.mkdir(parents=True, exist_ok=True)
    combined.to_file(destination, driver="GeoJSON")
    print("downloaded", destination, len(combined), "unique tract rows")
    return destination


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_manifest(paths: dict[str, tuple[Path, str, str]]) -> None:
    records = []
    for name, (path, metric, url) in paths.items():
        records.append(
            {
                "name": name,
                "metric": metric,
                "relative_path": path.relative_to(ROOT).as_posix(),
                "source_url": url,
                "bytes": path.stat().st_size,
                "sha256": sha256(path),
            }
        )
    INFO.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(records).to_csv(INFO / "equity_input_manifest.csv", index=False)
    print("wrote", INFO / "equity_input_manifest.csv")


def main(force: bool = False) -> None:
    acs = download_acs_population(force)
    blocks = download_census_block_population(force)
    svi = INPUT / "E1" / "svi2020_new_york.csv"
    fetch(
        "https://svi2.cdc.gov/webapi/Documents/download",
        svi,
        force=force,
        params={"year": 2020, "type": "csv", "category": "states", "name": "NEWYORK"},
    )
    e2, e4 = download_facdb(force)
    e5 = download_ejscreen(force)
    write_manifest(
        {
            "ACS 2021 tract population": (
                acs,
                "Residents; E2; E4; E6",
                "https://www2.census.gov/programs-surveys/acs/summary_file/2021/table-based-SF/data/5YRData/acsdt5y2021-b01003.dat",
            ),
            "2020 Census block population and TIGER internal points": (
                blocks,
                "Residents",
                "https://services.arcgis.com/P3ePLMYs2RVChkJx/ArcGIS/rest/services/New_York_Census_2020_Redistricting_Blocks/FeatureServer/0",
            ),
            "CDC SVI 2020 New York tracts": (
                svi,
                "E1",
                "https://www.atsdr.cdc.gov/place-health/php/svi/svi-data-documentation-download.html",
            ),
            "FacDB public K-12 schools 26v1": (
                e2,
                "E2",
                "https://data.cityofnewyork.us/City-Government/Facilities-Database/ji82-xba5",
            ),
            "FacDB selected human services 26v1": (
                e4,
                "E4",
                "https://data.cityofnewyork.us/City-Government/Facilities-Database/ji82-xba5",
            ),
            "EJSCREEN 2023 NYC tracts": (
                e5,
                "E5",
                "https://arcgis.netl.doe.gov/server/rest/services/Hosted/CCS_EJ_SJ_Data/FeatureServer/36",
            ),
            "MapPLUTO 26v2 (reused from M2)": (
                INPUT / "M2" / "nyc_pluto_26v2.parquet",
                "E2",
                "https://raw.githubusercontent.com/kjhealy/nycpluto/main/inst/extdata/nyc_pluto.parquet",
            ),
            "M4 pre-normalization output (reused)": (
                ROOT / "01_Data" / "03_Final" / "M4_pre_normalization.csv",
                "E6",
                "generated by 04_M4_Flood_Reporting.ipynb",
            ),
        }
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="replace equity inputs")
    args = parser.parse_args()
    main(args.force)
