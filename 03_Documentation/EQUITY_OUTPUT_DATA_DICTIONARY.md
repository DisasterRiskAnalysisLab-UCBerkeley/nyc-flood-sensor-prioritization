# Equity output data dictionary

The resident factor and each equity metric are written as a CSV and GeoPackage in `01_Data/03_Final`. The corresponding files in `01_Data/04_Normalized` retain every pre-normalization attribute and add one `*_percentile` field. Every file contains exactly 2,325 unique 2020 NYC Census tracts. GeoPackages add tract geometry in EPSG:4326.

## Common fields

| Field | Meaning |
|---|---|
| `boroct2020` | Seven-character borough–tract identifier used as the project key. |
| `boroname` | NYC borough name from the official tract layer. |
| `ntaname` | 2020 Neighborhood Tabulation Area name. |
| `total_population` | ACS 2021 five-year tract population, table B01003. |

## Residents

| Field | Unit / interpretation |
|---|---|
| `raw_tidal` | ACS 2021 residents allocated to Census-block points intersecting the 2050 high-tide footprint. |
| `raw_surge_100y`, `raw_surge_500y` | Allocated residents exposed to the respective 2020s coastal scenario. |
| `raw_storm_moderate`, `raw_storm_extreme` | Allocated residents exposed to the respective stormwater scenario. |
| `Residents_tidal` | Unweighted tidal exposed residents. |
| `Residents_surge` | `0.008 × raw_surge_100y + 0.002 × raw_surge_500y`. |
| `Residents_storm` | `0.09 × raw_storm_moderate + 0.01 × raw_storm_extreme`. |
| `Residents_total` | Sum of the three components; expected annual exposed-resident factor. |
| `Residents_percentile` | Ascending maximum-rank percentile among positive `Residents_total` values; zero exposure remains zero. |

## E1

| Field | Unit / interpretation |
|---|---|
| `svi_source_missing` | `True` when CDC reports `-999` or the project tract is absent from the CDC file. |
| `E1_total` | CDC 2020 overall SVI New York state percentile, 0–1. Source-missing tracts are explicitly assigned 0. Higher means more social vulnerability. |
| `E1_percentile` | Ascending maximum-rank project percentile among valid CDC records; flagged source-missing records remain zero. |

## E2

| Field | Unit / interpretation |
|---|---|
| `school_floor_area_allocated` | Square feet of retained public-school MapPLUTO building area allocated to the tract through the 800 m population-weighted service method. |
| `E2_total` | Allocated school floor area divided by tract population, square feet per resident. Higher means more service availability; reverse its direction during vulnerability normalization. |
| `E2_percentile` | Descending maximum-rank percentile among positive-population tracts. A lower service value means a higher vulnerability percentile; zero-population tracts remain zero. |

## E4

| Field | Unit / interpretation |
|---|---|
| `human_service_centers_allocated` | Fractional count of selected community, workforce, and senior-service centers allocated through the 800 m population-weighted method. |
| `E4_total` | Allocated centers per 10,000 residents. Higher means more service availability; reverse its direction during vulnerability normalization. |
| `E4_percentile` | Descending maximum-rank percentile among positive-population tracts. A lower service value means a higher vulnerability percentile; zero-population tracts remain zero. |

## E5

| Field | Unit / interpretation |
|---|---|
| `ejscreen_component_count` | Number of nonmissing EJSCREEN percentile components, maximum 12. |
| `ejscreen_source_missing` | `True` when fewer than 12 components are available. All such project tracts have zero population. |
| `E5_total` | Equal-weight mean of 12 EPA New York state environmental percentiles, scaled 0–1. Higher means greater environmental burden. |
| `E5_percentile` | Ascending maximum-rank project percentile among complete 12-component records; incomplete records remain zero. |

## E6

| Field | Unit / interpretation |
|---|---|
| `annual_311_calls` | Annual average of retained flood-related 311 reports over the M4 13-year period. |
| `annual_flooded_lots` | Expected annual flooded residential lots from `0.09 × moderate + 0.01 × extreme`. |
| `expected_annual_311_calls` | Through-origin regression prediction from annual flooded lots. |
| `e6_regression_slope_calls_per_lot` | Citywide fitted regression slope, repeated for traceability. |
| `E6_total` | Positive normalized reporting deficit: `max(0, expected − observed) / (1 + expected)`. Higher means greater under-reporting. |
| `E6_percentile` | Ascending maximum-rank percentile among positive deficits. Zero deficits remain zero. |

The percentile fields are project-level rankings for the subsequent AHP combination. The combined equity score will itself receive the separately retained second percentile normalization.
