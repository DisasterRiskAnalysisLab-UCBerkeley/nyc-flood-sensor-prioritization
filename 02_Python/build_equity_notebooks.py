from __future__ import annotations

from pathlib import Path

import nbformat as nbf


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "02_Python"


def make_notebook(title: str, purpose: str, cells: list[tuple[str, str]]):
    notebook = nbf.v4.new_notebook()
    notebook["metadata"]["kernelspec"] = {
        "display_name": "Python 3 (portable Conda)",
        "language": "python",
        "name": "python3",
    }
    notebook["metadata"]["language_info"] = {"name": "python", "version": "3.12"}
    notebook["cells"] = [nbf.v4.new_markdown_cell(f"# {title}\n\n{purpose}")]
    for kind, source in cells:
        notebook["cells"].append(
            nbf.v4.new_markdown_cell(source) if kind == "md" else nbf.v4.new_code_cell(source)
        )
    return notebook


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


IMPORTS = NOTEBOOK_BOOTSTRAP + """
import geopandas as gpd
import numpy as np
import pandas as pd

from metric_helpers import (
    INPUT, ROOT, add_conditional_percentile, add_positive_percentile,
    add_standard_components, aggregate_exposure, allocate_services_by_population,
    attach_metric_geometry, canonical_tract, load_population,
    load_pre_normalized_metric, load_tracts, write_metric,
    write_normalized_metric,
)

DIAGNOSTICS = ROOT / '03_Documentation' / 'Diagnostics'
DIAGNOSTICS.mkdir(parents=True, exist_ok=True)
pd.set_option('display.max_columns', 100)"""


def normalization_cells(
    metric: str,
    eligibility_expression: str,
    *,
    ascending: bool,
    explanation: str,
) -> list[tuple[str, str]]:
    total = f"{metric}_total"
    percentile = f"{metric}_percentile"
    direction = "ascending" if ascending else "descending"
    monotonic = "is_monotonic_increasing" if ascending else "is_monotonic_decreasing"
    return [
        (
            "md",
            "## Project percentile normalization\n\n"
            + explanation
            + " The published pre-normalization CSV is reloaded before ranking so ties are "
            "exactly reproducible from the repository files. Eligible values use "
            f"{direction} maximum-rank percentiles; excluded records remain zero. No "
            "winsorization, logarithm, min-max scaling, or z-score is applied at this stage."
        ),
        (
            "code",
            f"normalization_input = load_pre_normalized_metric('{metric}')\n"
            f"normalization_eligible = {eligibility_expression}\n"
            f"normalized = add_conditional_percentile(\n"
            f"    normalization_input, '{metric}', normalization_eligible, ascending={ascending}\n"
            f")\n"
            f"normalization_summary = write_normalized_metric(normalized, '{metric}')\n"
            "normalization_summary"
        ),
        (
            "code",
            f"assert normalized.loc[~normalization_eligible, '{percentile}'].eq(0.0).all()\n"
            f"assert normalized.loc[normalization_eligible, '{percentile}'].gt(0.0).all()\n"
            f"assert normalized['{percentile}'].between(0.0, 1.0).all()\n"
            f"assert np.isclose(normalized.loc[normalization_eligible, '{percentile}'].max(), 1.0)\n"
            f"assert normalized.loc[normalization_eligible].groupby('{total}')['{percentile}'].nunique().max() == 1\n"
            f"distribution_review = normalized.loc[normalization_eligible].groupby('{total}', as_index=False).agg(\n"
            f"    tracts=('boroct2020', 'size'), percentile=('{percentile}', 'first')\n"
            ")\n"
            f"assert distribution_review['percentile'].{monotonic}\n"
            "pd.Series({\n"
            "    'eligible_tracts': int(normalization_eligible.sum()),\n"
            "    'excluded_to_zero': int((~normalization_eligible).sum()),\n"
            f"    'unique_eligible_values': int(normalized.loc[normalization_eligible, '{total}'].nunique()),\n"
            f"    'minimum_nonzero_percentile': float(normalized.loc[normalization_eligible, '{percentile}'].min()),\n"
            f"    'tracts_at_one': int(normalized['{percentile}'].eq(1.0).sum()),\n"
            "})"
        ),
    ]


notebooks = {
    "13_Residents_Flood_Exposure.ipynb": make_notebook(
        "Expected annual flooded residents",
        "Distributes ACS tract population across 2020 Census blocks, estimates residents exposed to each validated flood scenario, applies the project annual-probability weights, and percentile-normalizes the completed metric.",
        [
            ("md", "## Data and methodological choice\n\nThe legacy workflow allocated tract population to MapPLUTO residential lots and then to roughly 1.08 million building footprints by estimated volume. This rebuild uses the much leaner 2020 Census block distribution, which includes household and group-quarters populations and avoids the legacy omission of populated tracts with no MapPLUTO residential units. Each block is represented by its official TIGER internal point. Within each tract, 2020 block counts are rescaled proportionally to reproduce the ACS 2021 tract population exactly; this combines block-scale spatial detail with the population vintage used by all rebuilt equity metrics.\n\nThe compact block file retains 2020 PL 94-171 total population from a public Census-derived ArcGIS service and official TIGER internal-point coordinates for the five NYC counties. Other inputs are the 2050 future-high-tide layer, 2020s 100- and 500-year coastal layers, and moderate/current and extreme/2080 stormwater layers. Tidal exposure is unweighted. Surge uses `0.008 × 100-year + 0.002 × 500-year`; stormwater uses `0.09 × moderate + 0.01 × extreme`."),
            ("code", IMPORTS),
            ("code", """population = load_population()
blocks = pd.read_csv(
    INPUT / 'Common' / 'census_blocks_2020_nyc_population.csv',
    dtype={'block_geoid':'string','boroct2020':'string','county_fips':'string'},
)
blocks['boroct2020'] = canonical_tract(blocks['boroct2020'])
blocks['decennial_population_2020'] = pd.to_numeric(blocks['decennial_population_2020'], errors='raise')
assert blocks['block_geoid'].is_unique
assert blocks[['latitude','longitude']].notna().all().all()

tract_block_population = blocks.groupby('boroct2020', as_index=False)['decennial_population_2020'].sum().rename(
    columns={'decennial_population_2020':'tract_decennial_population_2020'}
)
allocation = blocks.merge(tract_block_population, on='boroct2020', validate='many_to_one').merge(
    population[['boroct2020','total_population']], on='boroct2020', validate='many_to_one'
)
missing_distribution = allocation['total_population'].gt(0) & allocation['tract_decennial_population_2020'].eq(0)
assert not missing_distribution.any()
allocation['allocated_residents'] = np.where(
    allocation['tract_decennial_population_2020'].gt(0),
    allocation['total_population'] * allocation['decennial_population_2020']
    / allocation['tract_decennial_population_2020'],
    0.0,
)
allocation = gpd.GeoDataFrame(
    allocation,
    geometry=gpd.points_from_xy(allocation['longitude'], allocation['latitude']),
    crs=4326,
)
allocated_by_tract = allocation.groupby('boroct2020', as_index=False)['allocated_residents'].sum()
conservation = population.merge(allocated_by_tract, on='boroct2020', how='left').fillna({'allocated_residents':0.0})
conservation_error = float((conservation['allocated_residents'] - conservation['total_population']).abs().max())
print({
    'census_blocks': len(allocation),
    'positive_2020_population_blocks': int(allocation.decennial_population_2020.gt(0).sum()),
    '2020_decennial_population': int(allocation.decennial_population_2020.sum()),
    'allocated_acs_2021_population': float(allocation.allocated_residents.sum()),
    'maximum_population_conservation_error': conservation_error,
})"""),
            ("code", """raw = aggregate_exposure(
    allocation[['block_geoid','boroct2020','allocated_residents','geometry']],
    key_cols=['block_geoid'], value_col='allocated_residents'
)
metric = add_standard_components(raw, 'Residents', include_tidal=True)
result = attach_metric_geometry(metric)
summary = write_metric(result, 'Residents')
summary"""),
            ("code", """assert conservation_error < 1e-8
assert result['Residents_total'].ge(0).all()
assert result['boroct2020'].is_unique
assert (result['raw_tidal'] <= result['boroct2020'].map(population.set_index('boroct2020')['total_population']) + 1e-8).all()
result.drop(columns='geometry').describe().T"""),
            ("md", "## Positive-only percentile normalization\n\nThe completed expected annual flooded-resident total is normalized using the legacy combination rule. Zero-exposure tracts remain zero. Positive totals are ranked only against other positive totals in ascending order, and ties receive the largest occupied percentile. The published pre-normalization CSV is reloaded before ranking so the result is exactly reproducible from repository files."),
            ("code", """normalization_input = load_pre_normalized_metric('Residents')
normalized = add_positive_percentile(normalization_input, 'Residents')
normalization_summary = write_normalized_metric(normalized, 'Residents')
normalization_summary"""),
            ("code", """positive = normalized['Residents_total'].gt(0)
assert normalized.loc[~positive, 'Residents_percentile'].eq(0.0).all()
assert normalized.loc[positive, 'Residents_percentile'].gt(0.0).all()
assert normalized['Residents_percentile'].between(0.0, 1.0).all()
assert np.isclose(normalized.loc[positive, 'Residents_percentile'].max(), 1.0)
assert normalized.groupby('Residents_total')['Residents_percentile'].nunique().max() == 1
pd.Series({
    'positive_tracts': int(positive.sum()),
    'zero_tracts': int((~positive).sum()),
    'unique_positive_totals': int(normalized.loc[positive, 'Residents_total'].nunique()),
    'minimum_positive_percentile': float(normalized.loc[positive, 'Residents_percentile'].min()),
})"""),
        ],
    ),
    "08_E1_Social_Vulnerability.ipynb": make_notebook(
        "E1 — CDC Social Vulnerability Index",
        "Joins the 2020 CDC/ATSDR overall Social Vulnerability Index to NYC 2020 Census tracts, retains the source value, and creates a valid-record NYC percentile for project combination.",
        [
            ("md", "## Data and choices\n\nThe source is the official 2020 New York tract SVI CSV. `RPL_THEMES` is the overall CDC state-relative percentile. GEOID is used directly; no spatial overlap matching is needed. CDC sentinel values (`-999`) and the one project tract not present in the source are flagged before treatment. To remain consistent with the legacy project, source-missing/non-applicable tracts receive zero, but they remain explicitly identified in a diagnostic table. Flooded residents are not multiplied into E1 here."),
            ("code", IMPORTS),
            ("code", """population = load_population()
svi = pd.read_csv(INPUT / 'E1' / 'svi2020_new_york.csv', dtype={'FIPS':'string','STCNTY':'string'})
svi = svi[svi['STCNTY'].isin(['36005','36047','36061','36081','36085'])].copy()
svi = svi[['FIPS','COUNTY','LOCATION','E_TOTPOP','RPL_THEMES']].drop_duplicates('FIPS')
svi['RPL_THEMES'] = pd.to_numeric(svi['RPL_THEMES'], errors='coerce')
table = population.merge(svi, left_on='geoid', right_on='FIPS', how='left', validate='one_to_one')
table['svi_source_missing'] = table['RPL_THEMES'].isna() | table['RPL_THEMES'].lt(0)
table['E1_total'] = table['RPL_THEMES'].where(~table['svi_source_missing'], 0.0)
missing = table.loc[table['svi_source_missing'], ['boroct2020','geoid','total_population','COUNTY','LOCATION','E_TOTPOP','RPL_THEMES']]
missing.to_csv(DIAGNOSTICS / 'E1_svi_source_missing.csv', index=False)
print({'source_nyc_tracts': len(svi), 'project_tracts': len(table), 'source_missing': int(table.svi_source_missing.sum()), 'source_missing_positive_population': int((table.svi_source_missing & table.total_population.gt(0)).sum())})
missing.head(20)"""),
            ("code", """result = attach_metric_geometry(table[['boroct2020','total_population','svi_source_missing','E1_total']])
summary = write_metric(result, 'E1')
summary"""),
            ("code", """assert result['boroct2020'].is_unique
assert result['E1_total'].between(0, 1).all()
assert int(result['svi_source_missing'].sum()) == 98
result.drop(columns='geometry').describe().T"""),
            *normalization_cells(
                "E1",
                "~normalization_input['svi_source_missing'].astype(bool)",
                ascending=True,
                explanation="Higher CDC SVI indicates greater vulnerability. Only records with a valid CDC value enter the NYC ranking; the 98 flagged source-missing or non-applicable records remain zero. A valid source value of zero is ranked rather than treated as missing.",
            ),
        ],
    ),
    "09_E2_Public_School_Access.ipynb": make_notebook(
        "E2 — public-school floor area per capita",
        "Allocates public-school building floor area among census tracts within 800 metres, divides by tract population, and reverse-percentile-normalizes the service-availability measure.",
        [
            ("md", "## Data and choices\n\nPublic K–12 and public special-education facilities come from FacDB 26v1. Facilities are deduplicated by `uid`, then co-located schools are reduced to one MapPLUTO BBL so the lot building area is counted once. MapPLUTO 26v2 supplies `BldgArea`. The published 800 m tract buffer is used.\n\nThe legacy fixed cutoff is replaced with a robust, reproducible high-outlier rule: calculate `log(1 + BldgArea)`, then its one-sided modified z-score using the median and median absolute deviation (MAD); exclude values above 3.5. This standard robust threshold accommodates the strongly right-skewed area distribution. Every exclusion is exported by BBL."),
            ("code", IMPORTS),
            ("code", """facilities = pd.read_csv(INPUT / 'E2' / 'facdb_public_k12_schools_26v1.csv', dtype='string')
facilities = facilities.drop_duplicates('uid').copy()
facilities['bbl_key'] = facilities['bbl'].str.replace(r'\\.0$', '', regex=True).str.zfill(10)
facility_bbl = facilities.groupby('bbl_key', as_index=False).agg(
    school_facility_count=('uid','nunique'),
    school_names=('facname', lambda values: ' | '.join(sorted(set(values.dropna())))),
)
pluto = gpd.read_parquet(
    INPUT / 'M2' / 'nyc_pluto_26v2.parquet',
    columns=['bbl','address','ownername','bldgarea','version','geometry'],
)
pluto['bbl_key'] = pluto['bbl'].astype('string').str.replace(r'\\.0$', '', regex=True).str.zfill(10)
pluto = pluto.drop_duplicates('bbl_key')
school_lots = pluto.merge(facility_bbl, on='bbl_key', how='inner', validate='one_to_one')
school_lots['bldgarea'] = pd.to_numeric(school_lots['bldgarea'], errors='coerce')

unmatched = facility_bbl.loc[~facility_bbl['bbl_key'].isin(pluto['bbl_key'])].copy()
unmatched['exclusion_reason'] = 'FacDB BBL not found in MapPLUTO 26v2'
invalid_area = school_lots.loc[school_lots['bldgarea'].isna() | school_lots['bldgarea'].le(0)].copy()
invalid_area['exclusion_reason'] = 'missing or nonpositive MapPLUTO BldgArea'

positive = school_lots.loc[school_lots['bldgarea'].gt(0)].copy()
positive['log_bldgarea'] = np.log1p(positive['bldgarea'])
log_median = float(positive['log_bldgarea'].median())
log_mad = float((positive['log_bldgarea'] - log_median).abs().median())
positive['modified_z_log_area'] = 0.6745 * (positive['log_bldgarea'] - log_median) / log_mad
positive['is_high_outlier'] = positive['modified_z_log_area'].gt(3.5)
outliers = positive.loc[positive['is_high_outlier']].copy()
outliers['exclusion_reason'] = 'log-area modified z-score > 3.5'
retained = positive.loc[~positive['is_high_outlier']].copy()

exclusion_columns = ['bbl_key','address','ownername','bldgarea','school_facility_count','school_names','modified_z_log_area','exclusion_reason']
exclusions = pd.concat([
    unmatched.reindex(columns=exclusion_columns),
    invalid_area.reindex(columns=exclusion_columns),
    outliers.reindex(columns=exclusion_columns),
], ignore_index=True)
exclusions.to_csv(DIAGNOSTICS / 'E2_school_bbl_exclusions.csv', index=False)
threshold_area = float(np.expm1(log_median + 3.5 * log_mad / 0.6745))
print({'facdb_records': len(facilities), 'unique_facdb_bbl': len(facility_bbl), 'matched_bbl': len(school_lots), 'invalid_area': len(invalid_area), 'high_outliers': len(outliers), 'retained_school_bbl': len(retained), 'implied_area_threshold_sqft': threshold_area})
outliers[['bbl_key','address','ownername','bldgarea','modified_z_log_area']].sort_values('modified_z_log_area', ascending=False)"""),
            ("code", """sites = retained[['bbl_key','bldgarea','geometry']].rename(columns={'bbl_key':'site_id','bldgarea':'service_value'}).copy()
sites['geometry'] = sites.geometry.representative_point()
allocation, joined = allocate_services_by_population(sites, 'site_id', 'service_value', radius_m=800)
allocation['E2_total'] = np.where(
    allocation['total_population'].gt(0),
    allocation['allocated_value'] / allocation['total_population'],
    0.0,
)
allocation = allocation.rename(columns={'allocated_value':'school_floor_area_allocated'})
conservation_error = float(abs(joined['allocated_value'].sum() - retained['bldgarea'].sum()))
print({'school_area_sqft': float(retained.bldgarea.sum()), 'allocated_area_sqft': float(joined.allocated_value.sum()), 'conservation_error_sqft': conservation_error, 'school_tract_pairs': len(joined)})"""),
            ("code", """result = attach_metric_geometry(allocation[['boroct2020','total_population','school_floor_area_allocated','E2_total']])
summary = write_metric(result, 'E2')
summary"""),
            ("code", """assert conservation_error < 1e-5
assert result['E2_total'].ge(0).all()
assert result['boroct2020'].is_unique
result.drop(columns='geometry').describe().T"""),
            *normalization_cells(
                "E2",
                "normalization_input['total_population'].gt(0)",
                ascending=False,
                explanation="School space is a protective resource: less floor area per resident means greater vulnerability. Positive-population tracts therefore use a descending percentile rank. Inhabited tracts with zero accessible school area are eligible and receive the highest vulnerability percentile; zero-population tracts remain zero.",
            ),
        ],
    ),
    "10_E4_Human_Service_Access.ipynb": make_notebook(
        "E4 — human-service centers per capita",
        "Allocates selected community, workforce-development, and senior-service centers among census tracts within 800 metres, reports centers per 10,000 residents, and reverse-percentile-normalizes availability.",
        [
            ("md", "## Data and choices\n\nFacDB 26v1 is filtered during download to three manuscript-aligned subgroups: `COMMUNITY CENTERS AND COMMUNITY PROGRAMS`, `WORKFORCE DEVELOPMENT`, and `SENIOR SERVICES`. Records are deduplicated by FacDB `uid`; distinct services at the same coordinate are retained. The same 800 m population allocation used by E2 is applied."),
            ("code", IMPORTS),
            ("code", """centers = pd.read_csv(INPUT / 'E4' / 'facdb_selected_human_services_26v1.csv', dtype='string')
centers = centers.drop_duplicates('uid').copy()
centers['latitude'] = pd.to_numeric(centers['latitude'], errors='coerce')
centers['longitude'] = pd.to_numeric(centers['longitude'], errors='coerce')
valid_coordinate = centers['latitude'].between(40.4, 41.0) & centers['longitude'].between(-74.4, -73.6)
dropped = centers.loc[~valid_coordinate].copy()
dropped.to_csv(DIAGNOSTICS / 'E4_centers_invalid_coordinates.csv', index=False)
centers = centers.loc[valid_coordinate].copy()
category_counts = centers.groupby(['facsubgrp','factype'], dropna=False).size().rename('records').reset_index()
category_counts.to_csv(DIAGNOSTICS / 'E4_center_category_counts.csv', index=False)
points = gpd.GeoDataFrame(
    centers,
    geometry=gpd.points_from_xy(centers['longitude'], centers['latitude']),
    crs=4326,
)
points['service_value'] = 1.0
print({'downloaded_records': len(centers) + len(dropped), 'unique_valid_uid': len(points), 'invalid_coordinates': len(dropped), 'subgroups': centers.facsubgrp.value_counts().to_dict()})"""),
            ("code", """allocation, joined = allocate_services_by_population(points, 'uid', 'service_value', radius_m=800)
allocation['E4_total'] = np.where(
    allocation['total_population'].gt(0),
    allocation['allocated_value'] / allocation['total_population'] * 10000.0,
    0.0,
)
allocation = allocation.rename(columns={'allocated_value':'human_service_centers_allocated'})
conservation_error = float(abs(joined['allocated_value'].sum() - len(points)))
print({'centers': len(points), 'allocated_center_total': float(joined.allocated_value.sum()), 'conservation_error': conservation_error, 'center_tract_pairs': len(joined)})"""),
            ("code", """result = attach_metric_geometry(allocation[['boroct2020','total_population','human_service_centers_allocated','E4_total']])
summary = write_metric(result, 'E4')
summary"""),
            ("code", """assert conservation_error < 1e-9
assert result['E4_total'].ge(0).all()
assert result['boroct2020'].is_unique
result.drop(columns='geometry').describe().T"""),
            *normalization_cells(
                "E4",
                "normalization_input['total_population'].gt(0)",
                ascending=False,
                explanation="Human-service availability is a protective resource: fewer centers per resident means greater vulnerability. Positive-population tracts therefore use a descending percentile rank. Inhabited tracts with zero allocated centers are eligible and receive the highest vulnerability percentile; zero-population tracts remain zero.",
            ),
        ],
    ),
    "11_E5_Environmental_Burden.ipynb": make_notebook(
        "E5 — EJSCREEN environmental-burden composite",
        "Averages 12 EPA-provided 2023 New York state-percentile environmental indicators and creates a complete-record NYC percentile. Higher values consistently mean greater environmental burden.",
        [
            ("md", "## Data and choices\n\nThe 12 indicators match the legacy notebook: PM2.5, ozone, diesel PM, air-toxics cancer risk, respiratory hazard, traffic proximity, pre-1960 housing/lead-paint proxy, Superfund proximity, RMP proximity, hazardous-waste proximity, UST/LUST, and wastewater discharge. The toxic-releases-to-air indicator remains excluded for fidelity. EPA's supplied state percentiles are used directly, correcting the legacy notebook's reversed ranking direction. Missing components occur only in zero-population project tracts; those tracts receive zero and are explicitly flagged."),
            ("code", IMPORTS),
            ("code", """components = ['p_pm25','p_ozone','p_dslpm','p_cancer','p_resp','p_ptraf','p_ldpnt','p_pnpl','p_prmp','p_ptsdf','p_ust','p_pwdis']
ejscreen = gpd.read_file(INPUT / 'E5' / 'ejscreen_2023_nyc_tracts.geojson')
ejscreen['id'] = ejscreen['id'].astype('string').str.zfill(11)
ejscreen = ejscreen.drop_duplicates('id')
for column in components:
    ejscreen[column] = pd.to_numeric(ejscreen[column], errors='coerce')
    valid = ejscreen[column].dropna()
    assert valid.between(0, 100).all(), column
population = load_population()
table = population.merge(ejscreen[['id', *components]], left_on='geoid', right_on='id', how='left', validate='one_to_one')
table['ejscreen_component_count'] = table[components].notna().sum(axis=1)
table['ejscreen_source_missing'] = table['ejscreen_component_count'].lt(len(components))
incomplete_positive = table['ejscreen_source_missing'] & table['total_population'].gt(0)
assert not incomplete_positive.any(), table.loc[incomplete_positive, ['boroct2020','geoid','total_population']]
table['E5_total'] = table[components].mean(axis=1) / 100.0
table.loc[table['ejscreen_source_missing'], 'E5_total'] = 0.0
table.loc[table['ejscreen_source_missing'], ['boroct2020','geoid','total_population','ejscreen_component_count',*components]].to_csv(
    DIAGNOSTICS / 'E5_ejscreen_source_missing.csv', index=False
)
print({'downloaded_nyc_source_tracts': len(ejscreen), 'project_tracts': len(table), 'complete_project_tracts': int((~table.ejscreen_source_missing).sum()), 'incomplete_zero_population_tracts': int(table.ejscreen_source_missing.sum())})"""),
            ("code", """result = attach_metric_geometry(table[['boroct2020','total_population','ejscreen_component_count','ejscreen_source_missing','E5_total']])
summary = write_metric(result, 'E5')
summary"""),
            ("code", """assert result['E5_total'].between(0, 1).all()
assert int(result['ejscreen_source_missing'].sum()) == 51
assert result['boroct2020'].is_unique
result.drop(columns='geometry').describe().T"""),
            *normalization_cells(
                "E5",
                "~normalization_input['ejscreen_source_missing'].astype(bool)",
                ascending=True,
                explanation="Higher environmental burden means greater vulnerability. Only tracts with all 12 EJSCREEN components enter the NYC composite ranking; the 51 flagged incomplete records remain zero. This preserves the corrected direction and avoids treating missing values as genuinely low burden.",
            ),
        ],
    ),
    "12_E6_Flood_Underreporting.ipynb": make_notebook(
        "E6 — flood-reporting deficit",
        "Uses the validated M4 annual flood-report and flooded-residential-lot measures to quantify where expected reports exceed observed reports, then percentile-normalizes positive deficits.",
        [
            ("md", "## Data and choices\n\nE6 deliberately reuses the M4 2010–2022 time period, heavy-rain windows, seven 311 descriptors, deduplicated calls, residential MapPLUTO lots, and moderate/extreme stormwater weights. For positive-population tracts, a through-origin model `expected reports = m × annual flooded lots` is fit. The deficit is `max(0, expected − observed) / (1 + expected)`. This is algebraically equivalent to the legacy calculation but avoids temporary negative values."),
            ("code", IMPORTS),
            ("code", """m4 = pd.read_csv(ROOT / '01_Data' / '03_Final' / 'M4_pre_normalization.csv', dtype={'boroct2020':'string'})
m4['boroct2020'] = canonical_tract(m4['boroct2020'])
population = load_population()
table = population.merge(
    m4[['boroct2020','raw_311_calls','raw_storm_moderate','raw_storm_extreme','annual_311_calls','annual_flooded_lots']],
    on='boroct2020', how='left', validate='one_to_one'
)
assert table[['annual_311_calls','annual_flooded_lots']].notna().all().all()
eligible = table['total_population'].gt(0)
x = table.loc[eligible, 'annual_flooded_lots'].to_numpy(float)
y = table.loc[eligible, 'annual_311_calls'].to_numpy(float)
slope = float(np.dot(x, y) / np.dot(x, x))
table['e6_regression_slope_calls_per_lot'] = slope
table['expected_annual_311_calls'] = 0.0
table.loc[eligible, 'expected_annual_311_calls'] = slope * table.loc[eligible, 'annual_flooded_lots']
table['E6_total'] = 0.0
table.loc[eligible, 'E6_total'] = np.maximum(
    0.0,
    table.loc[eligible, 'expected_annual_311_calls'] - table.loc[eligible, 'annual_311_calls'],
) / (1.0 + table.loc[eligible, 'expected_annual_311_calls'])
print({'eligible_positive_population_tracts': int(eligible.sum()), 'slope_calls_per_flooded_lot': slope, 'positive_reporting_deficit_tracts': int(table.E6_total.gt(0).sum())})"""),
            ("code", """result = attach_metric_geometry(table[['boroct2020','total_population','annual_311_calls','annual_flooded_lots','expected_annual_311_calls','e6_regression_slope_calls_per_lot','E6_total']])
summary = write_metric(result, 'E6')
summary"""),
            ("code", """assert result['E6_total'].between(0, 1).all()
assert result['boroct2020'].is_unique
result.drop(columns='geometry').describe().T"""),
            *normalization_cells(
                "E6",
                "normalization_input['E6_total'].gt(0)",
                ascending=True,
                explanation="A larger positive reporting deficit means greater vulnerability. Only positive deficits enter the ranking; zero means no identified under-reporting and remains exactly zero.",
            ),
        ],
    ),
}


OUT.mkdir(parents=True, exist_ok=True)
for filename, notebook in notebooks.items():
    nbf.write(notebook, OUT / filename)
    print("wrote", filename)
