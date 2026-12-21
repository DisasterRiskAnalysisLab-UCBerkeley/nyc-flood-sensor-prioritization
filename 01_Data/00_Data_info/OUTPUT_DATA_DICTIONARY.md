# Output data dictionary

Each final CSV and GeoPackage contains one row per 2020 NYC Census tract.

| Field pattern | Meaning |
|---|---|
| `boroct2020` | Seven-character borough + 2020 Census tract identifier; primary key. |
| `boroname` | NYC borough name. |
| `ntaname` | 2020 Neighborhood Tabulation Area name. |
| `geometry` | Census-tract polygon (GeoPackage only). |
| `raw_tidal` | Unweighted quantity exposed to the 2050 future-high-tide footprint. |
| `raw_surge_100y` | Quantity exposed to the 2020s 100-year coastal footprint. |
| `raw_surge_500y` | Quantity exposed to the full 2020s 500-year coastal footprint. |
| `raw_storm_moderate` | Quantity exposed to moderate stormwater flooding with current sea levels. |
| `raw_storm_extreme` | Quantity exposed to extreme stormwater flooding with 2080 sea-level rise; high-tide-only category excluded. |
| `M*_tidal` | Tidal component, equal to `raw_tidal`, where applicable. |
| `M*_surge` | `0.008 × raw_surge_100y + 0.002 × raw_surge_500y`. |
| `M*_storm` | `0.09 × raw_storm_moderate + 0.01 × raw_storm_extreme`, except the M4 regression residual. |
| `M*_total` | Sum of applicable unnormalized components. |
| `M*_percentile` | Positive-only empirical percentile of `M*_total`, present only in `01_Data/04_Normalized`; zero totals remain zero and ties use the maximum occupied rank. |

Metric-specific fields:

- M4 `raw_311_calls`: unique flood-related calls in heavy-rain windows.
- M4 `annual_311_calls`: `raw_311_calls / 13`.
- M4 `annual_flooded_lots`: probability-weighted flooded residential-lot count.
- M4 `regression_slope`: through-origin flooded-lots-per-call slope, repeated for traceability.

The physical unit of each raw quantity is metric-specific: count (M1/M7), residential units (M2), AADT vehicles/day (M3), calls or lots (M4), average riders/day (M5), and reported asset area (M6).
