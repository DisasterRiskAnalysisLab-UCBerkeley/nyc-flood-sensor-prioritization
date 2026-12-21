from __future__ import annotations

from pathlib import Path

import nbformat as nbf


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "02_Python"


def notebook(title: str, purpose: str, cells: list[tuple[str, str]]):
    nb = nbf.v4.new_notebook()
    nb["metadata"]["kernelspec"] = {
        "display_name": "Python 3 (portable Conda)",
        "language": "python",
        "name": "python3",
    }
    nb["metadata"]["language_info"] = {"name": "python", "version": "3.12"}
    nb["cells"] = [nbf.v4.new_markdown_cell(f"# {title}\n\n{purpose}")]
    for kind, source in cells:
        nb["cells"].append(nbf.v4.new_markdown_cell(source) if kind == "md" else nbf.v4.new_code_cell(source))
    return nb


NOTEBOOK_BOOTSTRAP = """from pathlib import Path
import sys

_cwd = Path.cwd().resolve()
_candidates = [_cwd, _cwd / '02_Python'] + [parent / '02_Python' for parent in _cwd.parents]
PYTHON_DIR = next((path for path in _candidates if (path / 'metric_helpers.py').is_file()), None)
if PYTHON_DIR is None:
    raise RuntimeError('Could not locate 02_Python/metric_helpers.py; keep the repository structure intact.')
if str(PYTHON_DIR) not in sys.path:
    sys.path.insert(0, str(PYTHON_DIR))

from portable_env import configure_geospatial_environment
configure_geospatial_environment()"""


COMMON_IMPORTS = NOTEBOOK_BOOTSTRAP + """
import geopandas as gpd
import numpy as np
import pandas as pd

from metric_helpers import (
    INPUT, add_positive_percentile, add_standard_components, aggregate_exposure,
    assign_points_to_tracts, attach_metric_geometry, load_tracts,
    load_pre_normalized_metric, prepare_common_inputs, write_metric,
    write_normalized_metric,
)
pd.set_option('display.max_columns', 100)"""


def normalization_cells(metric: str) -> list[tuple[str, str]]:
    """Return the documented normalization and validation cells for one metric."""
    total = f"{metric}_total"
    percentile = f"{metric}_percentile"
    return [
        (
            "md",
            "## Positive-only percentile normalization\n\n"
            "The completed probability-weighted metric total is normalized only after all applicable "
            "hazard components have been combined. Zero-exposure tracts remain exactly zero. Positive "
            "totals are ranked only against other positive totals in ascending order. Equal totals receive "
            "the largest percentile occupied by the tied group, reproducing the final legacy notebook "
            "(`rank(method='max', pct=True)`). No logarithm, winsorization, per-capita conversion, tract-area "
            "adjustment, or scenario-by-scenario normalization is applied. Normalization reloads the published "
            "pre-normalization CSV so ties and ranks are exactly reproducible from the repository files. The "
            "pre-normalization files remain unchanged; normalized files are written separately to "
            "`01_Data/04_Normalized`."
        ),
        (
            "code",
            f"normalization_input = load_pre_normalized_metric('{metric}')\n"
            f"normalized = add_positive_percentile(normalization_input, '{metric}')\n"
            f"normalization_summary = write_normalized_metric(normalized, '{metric}')\n"
            "normalization_summary"
        ),
        (
            "code",
            f"positive = normalized['{total}'] > 0\n"
            f"assert normalized.loc[~positive, '{percentile}'].eq(0.0).all()\n"
            f"assert normalized.loc[positive, '{percentile}'].gt(0.0).all()\n"
            f"assert normalized['{percentile}'].between(0.0, 1.0).all()\n"
            f"assert np.isclose(normalized.loc[positive, '{percentile}'].max(), 1.0)\n"
            f"distribution_review = normalized.groupby('{total}', as_index=False).agg(\n"
            f"    tracts=('boroct2020', 'size'), percentile=('{percentile}', 'first')\n"
            ")\n"
            "assert normalized.groupby('" + total + "')['" + percentile + "'].nunique().max() == 1\n"
            "assert distribution_review['percentile'].is_monotonic_increasing\n"
            "distribution_review.tail(10)"
        ),
    ]


notebooks = {
    "00_Prepare_Common_Data.ipynb": notebook(
        "Prepare common geography and flood scenarios",
        "Builds spatially indexed local copies of the 2020 Census tracts and the five hazard scenarios used by the metric notebooks. This step does not calculate or normalize any metric.",
        [
            ("md", "## Choices\n\n- Census geography: official NYC 2020 Census tracts.\n- Tidal flooding: NYC future high tides, 2050 layer.\n- Coastal flooding: NYC Future Floodplain 2020s; nonblank `fld_zone` features are the 100-year footprint and the full layer is the 500-year footprint.\n- Stormwater: moderate rainfall (2.13 in/hr) with current sea levels and extreme rainfall (3.66 in/hr) with 2080 sea-level rise. Categories 1 and 2 are included; category 3 is excluded because it is future high tide and would duplicate the tidal scenario.\n- Multipart layers are exploded only to create an efficient spatial index; geometry is not simplified here."),
            ("code", NOTEBOOK_BOOTSTRAP + "\nimport warnings\nwarnings.filterwarnings('ignore', message=r'organizePolygons\\(\\) received a polygon with more than 100 parts.*')\nfrom metric_helpers import prepare_common_inputs\ncounts = prepare_common_inputs(force=True)\ncounts"),
            ("code", "assert counts['tracts'] == 2325\nassert all(counts[k] > 0 for k in counts if k != 'tracts')\nprint('Common inputs validated:', counts)"),
        ],
    ),
    "01_M1_Energy_Infrastructure.ipynb": notebook(
        "M1 — exposed electricity infrastructure",
        "Counts unique HIFLD power plants and electric substations in each tract and flood scenario, applies the project annual-probability weights, and percentile-normalizes the completed metric.",
        [
            ("md", "## Data and rules\n\nThe stored HIFLD lineage is retained. Public mirrors from the same ArcGIS publisher reproduce the original national record counts (11,810 plants and 75,328 substations); only an NYC bounding-box subset is stored here. All statuses are retained to match the original notebook. Plants are deduplicated by `PLANT_CODE`; substations by `ID`; points outside the official NYC tract boundary are removed."),
            ("code", COMMON_IMPORTS),
            ("code", "m1 = INPUT / 'M1'\nplants = gpd.read_file(m1 / 'power_plants_hifld_nyc_bbox.geojson').drop_duplicates('PLANT_CODE')\nsubstations = gpd.read_file(m1 / 'electric_substations_hifld_nyc_bbox.geojson').drop_duplicates('ID')\nplants['asset_id'] = 'PP_' + plants['PLANT_CODE'].astype(str)\nsubstations['asset_id'] = 'SS_' + substations['ID'].astype(str)\nplants_nyc = assign_points_to_tracts(plants[['asset_id', 'geometry']], 'asset_id')\nsubstations_nyc = assign_points_to_tracts(substations[['asset_id', 'geometry']], 'asset_id')\nassert len(plants_nyc) == 62\nassert len(substations_nyc) == 114\nassets = gpd.GeoDataFrame(pd.concat([plants_nyc, substations_nyc], ignore_index=True), crs=plants_nyc.crs)\nprint({'plants_in_nyc': len(plants_nyc), 'substations_in_nyc': len(substations_nyc), 'unique_assets': len(assets)})"),
            ("code", "raw = aggregate_exposure(assets, key_cols=['asset_id'])\nmetric = add_standard_components(raw, 'M1', include_tidal=True)\nresult = attach_metric_geometry(metric)\nsummary = write_metric(result, 'M1')\nsummary"),
            ("code", "assert result['M1_total'].ge(0).all()\nresult.drop(columns='geometry').describe().T"),
            *normalization_cells("M1"),
        ],
    ),
    "02_M2_Older_Residential_Units.ipynb": notebook(
        "M2 — exposed older residential units",
        "Sums residential units on MapPLUTO tax lots built from 1800 through 1960 that intersect each flood scenario, then percentile-normalizes the completed metric.",
        [
            ("md", "## Data and rules\n\nMapPLUTO 26v2 is used. `yearbuilt=1` and other implausible early values are excluded; 1800 is the first clearly non-outlier year in the live distribution and is the documented lower bound. Only lots with `unitsres > 0` are included. BBL is the deduplication key. A lot is exposed when any part intersects a hazard; all residential units on that unique lot are attributed to its official `bct2020` tract."),
            ("code", COMMON_IMPORTS),
            ("code", "pluto_path = INPUT / 'M2' / 'nyc_pluto_26v2.parquet'\nlots = gpd.read_parquet(pluto_path, columns=['bbl','bct2020','unitsres','yearbuilt','geometry'], filters=[('unitsres','>',0),('yearbuilt','>=',1800),('yearbuilt','<=',1960)])\nlots = lots.drop_duplicates('bbl').copy()\nlots['boroct2020'] = lots['bct2020'].astype('string').str.replace(r'\\.0$', '', regex=True).str.zfill(7)\nlots['unitsres'] = pd.to_numeric(lots['unitsres'], errors='coerce').fillna(0)\nlots = lots[lots['boroct2020'].isin(load_tracts()['boroct2020'])].to_crs(4326)\nassert lots['bbl'].is_unique\nassert lots['yearbuilt'].between(1800, 1960).all()\nprint({'eligible_unique_lots': len(lots), 'residential_units': float(lots.unitsres.sum()), 'year_min': int(lots.yearbuilt.min()), 'year_max': int(lots.yearbuilt.max())})"),
            ("code", "raw = aggregate_exposure(lots, key_cols=['bbl'], value_col='unitsres')\nmetric = add_standard_components(raw, 'M2', include_tidal=True)\nresult = attach_metric_geometry(metric)\nsummary = write_metric(result, 'M2')\nsummary"),
            ("code", "assert result['M2_total'].ge(0).all()\nresult.drop(columns='geometry').describe().T"),
            *normalization_cells("M2"),
        ],
    ),
    "03_M3_Traffic_AADT.ipynb": notebook(
        "M3 — exposed annual average daily traffic",
        "Sums 2019 NYSDOT AADT for unique full-roadway segments intersecting each flood scenario and tract, then percentile-normalizes the completed metric. No segment-length multiplier is used.",
        [
            ("md", "## Data and rules\n\nThe official NYSDOT 2019 Traffic Data Viewer geodatabase is used. Only `FullCount='Y'` records with valid AADT in the five NYC counties are retained, avoiding directional duplicate records. The segment key is `DOT_ID + RCStation + FROM_MEASURE + TO_MEASURE`. Roads are first split at tract boundaries; each segment is then counted once per tract and scenario. AADT is summed directly, exactly preserving the original metric concept; flooded segment length is not used and the old unexplained manual tract override is removed."),
            ("code", COMMON_IMPORTS),
            ("code", "aadt_path = INPUT / 'M3' / 'NYSDOT_TDV_AADT_2019_NYC.fgb'\ncols = ['DOT_ID','RCStation','FROM_MEASURE','TO_MEASURE','CountyFIPS','FullCount','AADT','geometry']\nroads = gpd.read_file(aadt_path, columns=cols)\nroads = roads[(roads['FullCount'] == 'Y') & roads['CountyFIPS'].isin(['005','047','061','081','085'])].copy()\nroads['AADT'] = pd.to_numeric(roads['AADT'], errors='coerce')\nroads = roads[roads['AADT'].notna() & (roads['AADT'] >= 0) & roads.geometry.notna()]\nroads['segment_key'] = roads[['DOT_ID','RCStation','FROM_MEASURE','TO_MEASURE']].astype(str).agg('|'.join, axis=1)\n# Duplicate keys have identical AADT; union their linework so record order cannot change exposure.\nroads = roads[['segment_key','AADT','geometry']].dissolve(by='segment_key', as_index=False, aggfunc={'AADT':'max'}).to_crs(2263)\ntracts = load_tracts()[['boroct2020','geometry']].to_crs(2263)\npieces = gpd.overlay(roads[['segment_key','AADT','geometry']], tracts, how='intersection', keep_geom_type=True)\npieces = pieces.drop_duplicates(['segment_key','boroct2020'])\nassert not pieces.duplicated(['segment_key','boroct2020']).any()\nprint({'unique_nyc_segments': len(roads), 'segment_tract_pairs': len(pieces), 'aadt_sum_before_scenarios': float(pieces.AADT.sum())})"),
            ("code", "raw = aggregate_exposure(pieces, key_cols=['segment_key','boroct2020'], value_col='AADT', scenarios=['surge_100y','surge_500y','storm_moderate','storm_extreme'])\nmetric = add_standard_components(raw, 'M3', include_tidal=False)\nresult = attach_metric_geometry(metric)\nsummary = write_metric(result, 'M3')\nsummary"),
            ("code", "assert 'raw_tidal' not in result\nassert result['M3_total'].ge(0).all()\nresult.drop(columns='geometry').describe().T"),
            *normalization_cells("M3"),
        ],
    ),
    "04_M4_Flood_Reporting.ipynb": notebook(
        "M4 — flood-reporting excess",
        "Compares flood-related 311 calls around heavy-rain events with the expected annual number of flooded residential tax lots, then percentile-normalizes the completed regression-residual metric.",
        [
            ("md", "## Data and rules\n\nASOS observations for JFK, LGA, and Central Park identify days with any one-hour precipitation observation above 1 inch. The original ±24-hour window is retained, overlapping windows are merged, and 311 records are requested through the API only for those windows. Seven explicitly flood-related descriptors are retained; generic heavy-flow and slow-leak calls are excluded. Calls are deduplicated by `unique_key`. Flooded lots are unique residential (`unitsres > 0`) MapPLUTO BBLs. The regression passes through the origin, matching the original method. The regression residual is retained before the common percentile normalization below."),
            ("code", COMMON_IMPORTS),
            ("code", "calls = pd.read_csv(INPUT / 'M4' / '311_flood_calls_heavy_rain_2010_2022.csv')\ncalls = calls.drop_duplicates('unique_key').dropna(subset=['latitude','longitude'])\ncall_points = gpd.GeoDataFrame(calls, geometry=gpd.points_from_xy(calls.longitude, calls.latitude), crs=4326)\ncall_points = assign_points_to_tracts(call_points, 'unique_key')\ncall_counts = call_points.groupby('boroct2020').size().rename('raw_311_calls').reset_index()\npluto_path = INPUT / 'M2' / 'nyc_pluto_26v2.parquet'\nlots = gpd.read_parquet(pluto_path, columns=['bbl','bct2020','unitsres','geometry'], filters=[('unitsres','>',0)])\nlots = lots.drop_duplicates('bbl').copy()\nlots['boroct2020'] = lots['bct2020'].astype('string').str.replace(r'\\.0$', '', regex=True).str.zfill(7)\nlots = lots[lots['boroct2020'].isin(load_tracts()['boroct2020'])].to_crs(4326)\nprint({'unique_heavy_rain_calls_in_nyc': len(call_points), 'unique_residential_lots': len(lots)})"),
            ("code", "lot_raw = aggregate_exposure(lots, key_cols=['bbl'], scenarios=['storm_moderate','storm_extreme'])\ntable = pd.DataFrame({'boroct2020': load_tracts()['boroct2020']}).merge(call_counts, on='boroct2020', how='left').merge(lot_raw, on='boroct2020', how='left')\ntable = table.fillna(0)\ntable['annual_311_calls'] = table['raw_311_calls'] / 13.0\ntable['annual_flooded_lots'] = 0.09 * table['raw_storm_moderate'] + 0.01 * table['raw_storm_extreme']\nx = table['annual_311_calls'].to_numpy(float)\ny = table['annual_flooded_lots'].to_numpy(float)\nslope = float(np.dot(x, y) / np.dot(x, x))\npredicted = slope * x\ntable['regression_slope'] = slope\ntable['M4_storm'] = np.where(y >= predicted, 0.0, np.abs(y - predicted) / (1.0 + predicted))\ntable['M4_total'] = table['M4_storm']\nresult = attach_metric_geometry(table)\nsummary = write_metric(result, 'M4')\nprint({'slope_lots_per_call': slope, **summary})"),
            ("code", "assert calls['unique_key'].is_unique\nassert result['M4_total'].ge(0).all()\nresult.drop(columns='geometry').describe().T"),
            *normalization_cells("M4"),
        ],
    ),
    "05_M5_Subway_Ridership.ipynb": notebook(
        "M5 — exposed subway ridership",
        "Sums average daily 2025 entries at MTA subway station complexes exposed to surge and stormwater scenarios, then percentile-normalizes the completed metric.",
        [
            ("md", "## Data and rules\n\nThe MTA monthly station-complex ridership dataset is aggregated through its API for calendar 2025. Complexes are deduplicated by `station_complex_id`, and annual ridership is divided by 365. The point location represents the entire complex. Tidal flooding is omitted, matching the original M5 definition; surge and stormwater weights are unchanged."),
            ("code", COMMON_IMPORTS),
            ("code", "stations = pd.read_csv(INPUT / 'M5' / 'mta_subway_station_complex_ridership_2025.csv').drop_duplicates('station_complex_id')\nstations['average_daily_ridership'] = pd.to_numeric(stations['ridership_2025'], errors='coerce').fillna(0) / 365.0\npoints = gpd.GeoDataFrame(stations, geometry=gpd.points_from_xy(stations.longitude, stations.latitude), crs=4326)\npoints = assign_points_to_tracts(points, 'station_complex_id')\nassert points['station_complex_id'].is_unique\nprint({'station_complexes': len(points), 'annual_ridership': float(points.ridership_2025.sum()), 'average_daily_ridership': float(points.average_daily_ridership.sum())})"),
            ("code", "raw = aggregate_exposure(points, key_cols=['station_complex_id'], value_col='average_daily_ridership', scenarios=['surge_100y','surge_500y','storm_moderate','storm_extreme'])\nmetric = add_standard_components(raw, 'M5', include_tidal=False)\nresult = attach_metric_geometry(metric)\nsummary = write_metric(result, 'M5')\nsummary"),
            ("code", "assert result['M5_total'].ge(0).all()\nresult.drop(columns='geometry').describe().T"),
            *normalization_cells("M5"),
        ],
    ),
    "06_M6_Green_Infrastructure.ipynb": notebook(
        "M6 — exposed constructed green infrastructure",
        "Sums the asset area of constructed NYC DEP green-infrastructure assets exposed to each flood scenario, then percentile-normalizes the completed metric.",
        [
            ("md", "## Data and rules\n\nFour current NYC DEP datasets are combined: point assets, medians, porous right-of-way assets, and regulated-development projects. The API filters `status_gro='Constructed'`. Assets are deduplicated across sources by `asset_id`. Polygon assets use a representative point so one asset and its full documented `asset_area` are assigned once to one tract and scenario; this avoids boundary fragmentation and double counting."),
            ("code", COMMON_IMPORTS),
            ("code", "files = sorted((INPUT / 'M6').glob('*.geojson'))\nframes = [gpd.read_file(path).to_crs(4326) for path in files]\nassets = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=4326)\nsource_rows = len(assets)\nassets = assets.drop_duplicates('asset_id').copy()\nassets['asset_area'] = pd.to_numeric(assets['asset_area'], errors='coerce').fillna(0)\nassets = assets[assets['asset_area'] >= 0]\nassets['geometry'] = assets.geometry.representative_point()\nassets = assign_points_to_tracts(assets, 'asset_id')\nassert assets['asset_id'].is_unique\nprint({'source_rows': source_rows, 'unique_constructed_assets_in_nyc': len(assets), 'asset_area_sum': float(assets.asset_area.sum())})"),
            ("code", "raw = aggregate_exposure(assets, key_cols=['asset_id'], value_col='asset_area')\nmetric = add_standard_components(raw, 'M6', include_tidal=True)\nresult = attach_metric_geometry(metric)\nsummary = write_metric(result, 'M6')\nsummary"),
            ("code", "assert result['M6_total'].ge(0).all()\nresult.drop(columns='geometry').describe().T"),
            *normalization_cells("M6"),
        ],
    ),
    "07_M7_Remediation_Sites.ipynb": notebook(
        "M7 — exposed active or hazardous remediation sites",
        "Counts unique NYC environmental-remediation sites in the approved active/hazardous classes exposed to each flood scenario, then percentile-normalizes the completed metric.",
        [
            ("md", "## Data and rules\n\nThe NYSDEC Environmental Remediation Sites API is filtered to DEC Region 2 and classes `02`, `A`, `P`, and `PR`. Class `04` is explicitly excluded, as are completed/no-further-action classes. The meaning of the retained classes is: 02 = significant threat, A = active, P = possible contamination, PR = RCRA corrective action. Records are deduplicated by `program_number` rather than geometry so distinct sites at one coordinate are not collapsed."),
            ("code", COMMON_IMPORTS),
            ("code", "sites = gpd.read_file(INPUT / 'M7' / 'environmental_remediation_sites_active_nyc.geojson')\nsites = sites[sites['siteclass'].isin(['02','A','P','PR'])].drop_duplicates('program_number').copy()\nsites = assign_points_to_tracts(sites, 'program_number')\nassert sites['program_number'].is_unique\nassert set(sites['siteclass']).issubset({'02','A','P','PR'})\nprint({'unique_sites_in_api_file': 500, 'unique_sites_in_nyc_tracts': len(sites), 'classes': sites.siteclass.value_counts().to_dict()})"),
            ("code", "raw = aggregate_exposure(sites, key_cols=['program_number'])\nmetric = add_standard_components(raw, 'M7', include_tidal=True)\nresult = attach_metric_geometry(metric)\nsummary = write_metric(result, 'M7')\nsummary"),
            ("code", "assert result['M7_total'].ge(0).all()\nresult.drop(columns='geometry').describe().T"),
            *normalization_cells("M7"),
        ],
    ),
}


OUT.mkdir(parents=True, exist_ok=True)
for filename, nb in notebooks.items():
    nbf.write(nb, OUT / filename)
    print("wrote", filename)
