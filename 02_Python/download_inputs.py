from __future__ import annotations

import argparse
import shutil
import tempfile
import zipfile
from pathlib import Path

from portable_env import configure_geospatial_environment

configure_geospatial_environment()

import geopandas as gpd
import requests


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "01_Data" / "01_Input"
HEADERS = {"User-Agent": "NYC-flood-metrics-research/1.0"}


def fetch(url: str, destination: Path, force: bool = False, params: dict | None = None) -> None:
    if destination.exists() and destination.stat().st_size > 0 and not force:
        print("exists", destination)
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, params=params, headers=HEADERS, stream=True, timeout=600) as response:
        response.raise_for_status()
        with destination.open("wb") as output:
            for chunk in response.iter_content(1024 * 1024):
                if chunk:
                    output.write(chunk)
    print("downloaded", destination)


def fetch_zip(url: str, destination_dir: Path, force: bool = False) -> None:
    if destination_dir.exists() and any(destination_dir.iterdir()) and not force:
        print("exists", destination_dir)
        return
    destination_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="flood-metrics-") as temp:
        archive = Path(temp) / "download.zip"
        fetch(url, archive, force=True)
        with zipfile.ZipFile(archive) as zipped:
            zipped.extractall(destination_dir)
    print("extracted", destination_dir)


def socrata(base: str, destination: Path, select: str | None = None, where: str | None = None,
             group: str | None = None, limit: int = 50000, force: bool = False) -> None:
    params = {"$limit": limit}
    if select:
        params["$select"] = select
    if where:
        params["$where"] = where
    if group:
        params["$group"] = group
    fetch(base, destination, force=force, params=params)


def main(force: bool = False) -> None:
    # Common geography and hazards.
    socrata(
        "https://data.cityofnewyork.us/resource/63ge-mke6.geojson",
        INPUT / "Common" / "nyc_census_tracts_2020.geojson", limit=5000, force=force,
    )
    socrata(
        "https://data.cityofnewyork.us/resource/aqw3-vugz.geojson",
        INPUT / "Common" / "future_floodplain_2020s.geojson", limit=5000, force=force,
    )
    arcgis_common = {"where": "Flooding_Category IN (1,2)", "outFields": "*", "outSR": 4326,
                     "geometryPrecision": 5, "f": "geojson"}
    fetch(
        "https://services2.arcgis.com/IsDCghZ73NgoYoz5/ArcGIS/rest/services/Moderate_Current_Sea_Levels/FeatureServer/0/query",
        INPUT / "Common" / "stormwater_moderate_current.geojson", force, arcgis_common,
    )
    for category in (1, 2):
        params = dict(arcgis_common, where=f"Flooding_Category={category}")
        fetch(
            "https://services2.arcgis.com/IsDCghZ73NgoYoz5/ArcGIS/rest/services/Extreme_2080_Sea_Level_Rise/FeatureServer/0/query",
            INPUT / "Common" / f"stormwater_extreme_2080_cat{category}.geojson", force, params,
        )
    fetch_zip(
        "https://data.cityofnewyork.us/api/views/xbxf-ev5m/files/36476abc-519f-4cbb-8070-31bc6c1d9084?download=true&filename=nyc_future_high_tide_sea_level_rise.gdb.zip",
        INPUT / "Common" / "HighTide", force,
    )

    # M1: exact HIFLD lineage; retain only an NYC bounding-box subset.
    bbox = "-74.3,40.47,-73.65,40.95"
    arcgis_bbox = {"where": "1=1", "geometry": bbox, "geometryType": "esriGeometryEnvelope",
                   "inSR": 4326, "spatialRel": "esriSpatialRelIntersects", "outFields": "*",
                   "outSR": 4326, "f": "geojson"}
    fetch(
        "https://services5.arcgis.com/HDRa0B57OVrv2E1q/arcgis/rest/services/Power_Plants/FeatureServer/0/query",
        INPUT / "M1" / "power_plants_hifld_nyc_bbox.geojson", force, arcgis_bbox,
    )
    fetch(
        "https://services5.arcgis.com/HDRa0B57OVrv2E1q/arcgis/rest/services/Electric_Substations/FeatureServer/0/query",
        INPUT / "M1" / "electric_substations_hifld_nyc_bbox.geojson", force, arcgis_bbox,
    )

    # M2 / M4 MapPLUTO 26v2 compact GeoParquet.
    fetch(
        "https://raw.githubusercontent.com/kjhealy/nycpluto/main/inst/extdata/nyc_pluto.parquet",
        INPUT / "M2" / "nyc_pluto_26v2.parquet", force,
    )

    # M3: download the official statewide archive temporarily and retain only
    # the NYC counties and fields used by the metric.
    aadt_target = INPUT / "M3" / "NYSDOT_TDV_AADT_2019_NYC.fgb"
    if force or not aadt_target.exists():
        with tempfile.TemporaryDirectory(prefix="aadt-2019-") as temp:
            extracted = Path(temp) / "extracted"
            fetch_zip(
                "https://dot.ny.gov/document/tdv-gdb-shapefile-aadt-2019zip",
                extracted, force=True,
            )
            gdb = next(extracted.rglob("*.gdb"))
            columns = ["DOT_ID", "RCStation", "FROM_MEASURE", "TO_MEASURE", "CountyFIPS",
                       "FullCount", "AADT", "geometry"]
            roads = gpd.read_file(gdb, layer="NYSDOT_TDV_AADT_2019", columns=columns)
            roads = roads[roads["CountyFIPS"].isin(["005", "047", "061", "081", "085"])]
            roads = roads.dropna(subset=["geometry"])
            aadt_target.parent.mkdir(parents=True, exist_ok=True)
            if aadt_target.exists():
                aadt_target.unlink()
            roads.to_file(aadt_target, driver="FlatGeobuf")
            print("prepared", aadt_target, len(roads), "NYC rows")

    # M4 precipitation. 311 calls are subsequently retrieved by download_m4_311.py.
    rainfall = {
        "station": ["JFK", "LGA", "NYC"], "data": "p01i",
        "year1": 2010, "month1": 1, "day1": 1, "year2": 2023, "month2": 1, "day2": 1,
        "tz": "America/New_York", "format": "onlycomma", "latlon": "no", "elev": "no",
        "missing": "empty", "trace": "0.0001", "direct": "no", "report_type": [1, 2],
    }
    fetch(
        "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py",
        INPUT / "M4" / "asos_precip_observations_2010_2022.csv", force, rainfall,
    )

    # M5 API-side aggregation of the compact monthly dataset.
    socrata(
        "https://data.ny.gov/resource/ak4z-sape.csv",
        INPUT / "M5" / "mta_subway_station_complex_ridership_2025.csv",
        select="station_complex_id,station_complex,latitude,longitude,sum(ridership) as ridership_2025",
        where="month >= '2025-01-01T00:00:00.000' AND month < '2026-01-01T00:00:00.000'",
        group="station_complex_id,station_complex,latitude,longitude", limit=5000, force=force,
    )

    # M6 constructed green infrastructure only.
    for dataset, filename in {
        "df32-vzax": "gi_point_assets_constructed.geojson",
        "drep-uzs7": "gi_medians_constructed.geojson",
        "n7f2-dyvt": "gi_porous_row_constructed.geojson",
        "fm4z-qud6": "gi_regulated_projects_constructed.geojson",
    }.items():
        socrata(f"https://data.cityofnewyork.us/resource/{dataset}.geojson", INPUT / "M6" / filename,
                 where="status_gro='Constructed'", force=force)

    # M7 distinct, geocoded NYC records in approved classes.
    socrata(
        "https://data.ny.gov/resource/c6ci-rzpg.geojson",
        INPUT / "M7" / "environmental_remediation_sites_active_nyc.geojson",
        select=("distinct program_number,program_type,program_facility_name,siteclass,address1,locality,"
                "county,zipcode,dec_region,latitude,longitude,georeference"),
        where="dec_region='2' AND siteclass IN('02','A','P','PR') AND georeference IS NOT NULL",
        force=force,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="replace already-downloaded inputs")
    args = parser.parse_args()
    main(args.force)
