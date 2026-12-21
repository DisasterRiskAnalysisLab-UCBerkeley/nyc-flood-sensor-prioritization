# Resident exposure and equity-metric normalization

This document specifies the resident exposure factor and the common project normalization of E1, E2, E4, E5, and E6. The implementation follows the paper's percentile-ranking approach and the legacy notebooks' directions. The completed resident-adjusted equity composite is also percentile-ranked a second time in the final-index notebook, matching the retained legacy behavior.

## Resident exposure factor

### Method

The resident factor estimates the expected annual number of residents exposed to the five flood scenarios already validated for the use-case metrics.

1. Load 2020 Census PL 94-171 block population and each block's official TIGER internal point for the five NYC counties.
2. Assign each block to its 2020 project tract by GEOID.
3. Within each tract, distribute the ACS 2021 five-year tract population across its blocks in proportion to their 2020 decennial population. This preserves block-scale population distribution while making the allocated total exactly equal to the population vintage used by the equity metrics.
4. A block's allocated population is exposed when its internal point intersects a scenario polygon.
5. Sum the exposed population by tract and scenario, then calculate:

   - `Residents_tidal = raw_tidal`;
   - `Residents_surge = 0.008 × raw_surge_100y + 0.002 × raw_surge_500y`;
   - `Residents_storm = 0.09 × raw_storm_moderate + 0.01 × raw_storm_extreme`;
   - `Residents_total = Residents_tidal + Residents_surge + Residents_storm`.

Tidal exposure is unweighted. The surge and stormwater expressions reproduce the same mutually exclusive annual-probability interpretation used by M1–M7.

This is a deliberate lean replacement for the legacy building-volume allocation. It uses 37,970 blocks instead of roughly 1.08 million building footprints, includes household and group-quarters population, and avoids assumptions about residential floor area and occupancy within individual buildings. The tradeoff is that a single internal point represents each block; it is suitable for the tract-level index but is not a building-level flood-loss model.

### Resident normalization

Tracts with `Residents_total = 0` remain zero. The 1,159 positive-exposure tracts are ranked in ascending order among positive tracts only:

`Residents_percentile_i = max-rank(Residents_total_i) / number of positive tracts`

Maximum-rank tie handling gives equal totals the same percentile. There are 1,158 unique positive totals, one two-tract tie, a minimum positive percentile of 0.000863, and a maximum of 1.

### Resident checks

- All 2,325 project tracts are present once.
- Block allocations reproduce every tract's ACS 2021 population to floating-point tolerance.
- Every raw scenario count is nonnegative and cannot exceed the tract population.
- The component equations reproduce `Residents_total` exactly.
- CSV and GeoPackage attributes match.
- The archived resident file is used only as a diagnostic comparison, never as an input or acceptance target. The methods are materially different, so disagreement is expected; the comparison is recorded in `Diagnostics/Residents_legacy_comparison.json`.

## Equity normalization rules

Every notebook first writes its pre-normalization output, reloads the published CSV, and then adds one percentile field. This makes the distributed pre-normalization file the exact source of the ranks. No logarithm, winsorization, min-max scaling, z-score transformation, or imputation is applied during normalization.

For an eligible set of `n` tracts, maximum-rank percentiles are:

`percentile_i = max-rank(value_i) / n`

Ascending ranks are used when a larger raw value means greater vulnerability. Descending ranks are used when a smaller raw value means greater vulnerability. Records excluded by a metric's explicit source or population rule remain zero and do not enter the denominator.

| Metric | Eligible records | Direction | Interpretation of percentile 1 |
|---|---|---|---|
| E1 | Valid CDC SVI records (`svi_source_missing = False`) | Ascending | Highest social vulnerability |
| E2 | Positive-population tracts | Descending | Least accessible public-school floor area per resident |
| E4 | Positive-population tracts | Descending | Least accessible selected human services per resident |
| E5 | Complete 12-component EJSCREEN records | Ascending | Highest environmental burden |
| E6 | Positive reporting deficits (`E6_total > 0`) | Ascending | Largest flood-reporting deficit |

The direction reversal for E2 and E4 is performed by descending ranks, not by changing the raw values. A positive-population tract with zero accessible service therefore receives percentile 1. Zero-population tracts remain zero because a per-resident service measure is undefined for them. E6's zero values mean no measured deficit and remain zero rather than being assigned a positive rank.

## Executed distribution review

| Metric | Eligible | Excluded to zero | Unique eligible values | Tied value groups | Largest tie | Minimum nonzero percentile | Tracts at 1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Residents | 1,159 | 1,166 | 1,158 | 1 | 2 | 0.000863 | 1 |
| E1 | 2,227 | 98 | 2,194 | 33 | 2 | 0.000449 | 1 |
| E2 | 2,239 | 86 | 2,106 | 109 | 6 | 0.000447 | 3 |
| E4 | 2,239 | 86 | 1,403 | 292 | 213 | 0.000447 | 213 |
| E5 | 2,274 | 51 | 381 | 282 | 25 | 0.000440 | 1 |
| E6 | 431 | 1,894 | 364 | 35 | 13 | 0.002320 | 1 |

E4's 213 tracts at percentile 1 are positive-population tracts with no selected human-service allocation. This is a real distributional feature, not a ranking error. E5 has many ties because it averages twelve integer source percentiles. The maximum-rank rule is therefore important and is applied consistently.

## Independent validation

`02_Python/validate_equity_normalized_outputs.py` independently reloads all pre-normalization, normalized CSV, and normalized GeoPackage files. It recomputes eligibility and ranks, checks direction and ties, confirms that pre-normalization fields are unchanged, validates resident component equations, and compares CSV/GPKG attributes. All checks pass. Machine-readable results are in `EQUITY_NORMALIZATION_VALIDATION.csv`.

