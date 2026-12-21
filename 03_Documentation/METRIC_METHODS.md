# Metric methods before normalization

## Common hazard rules

All metrics use NYC 2020 Census tracts (`boroct2020`) and explicit unique identifiers. Spatially fragmented joins are deduplicated before aggregation.

- Tidal: 2050 future-high-tide exposure, unweighted.
- Surge: `0.008 × raw_surge_100y + 0.002 × raw_surge_500y`.
- Stormwater: `0.09 × raw_storm_moderate + 0.01 × raw_storm_extreme`.
- `M*_total` is the sum of the components applicable to that metric.
- No min-max scaling, quantile ranking, percentile, z-score, or other normalization is applied while constructing the pre-normalization `M*_total` fields. The completed totals are normalized afterward as documented in `NORMALIZATION.md`.

The 0.008/0.002 and 0.09/0.01 expressions treat the larger footprint as the full lower-probability event extent. They reproduce the original weighting logic: 0.8% exclusive 100-year contribution plus 0.2% 500-year, and 9% exclusive moderate contribution plus 1% extreme.

## M1 — electricity infrastructure

Count power plants plus substations per tract and scenario. Plants are deduplicated by `PLANT_CODE`; substations by `ID`. All source statuses are retained to match the stored HIFLD lineage. Final components include tidal, surge, and stormwater.

## M2 — older residential units

Use MapPLUTO lots with `unitsres > 0` and `1800 <= yearbuilt <= 1960`. The 1800 lower bound removes the clearly invalid values such as 1 while retaining the first substantial, plausible part of the distribution. Deduplicate by BBL. If any part of a lot intersects a scenario, its full residential-unit count is assigned once to the lot's official 2020 tract. Final components include tidal, surge, and stormwater.

## M3 — traffic

Use NYSDOT 2019 records with `FullCount='Y'`, a valid nonnegative AADT, a geometry, and an NYC county FIPS code. The unique segment key is `DOT_ID + RCStation + FROM_MEASURE + TO_MEASURE`. Duplicate keys have identical AADT; their linework is unioned so input record order cannot alter exposure. Split roads at tract boundaries, retain one segment–tract record per scenario, and sum AADT. **AADT is not multiplied by flooded segment length.** No manual tract override is used. Final components include surge and stormwater only.

Tidal exposure is deliberately omitted. A diagnostic intersection with the 2050 future-high-tide footprint found 176 unique road segments, but 133 carry a NYSDOT Bridge ID and six more are explicitly identified as tunnels or tunnel approaches. Together these account for 79.0% of candidate segments and 94.4% of their naïve AADT sum. The remaining 37 include both plausible low-lying streets and records whose grade cannot be established from the AADT source. Because the tidal polygon represents ground-plane inundation and the traffic source contains no road-deck elevation, adding the raw intersections would mix true street exposure with bridge/tunnel artifacts. The unmodified surge-and-stormwater definition is therefore retained. Candidate records are preserved in `03_Documentation/Diagnostics/M3_tidal_candidates.csv`.

## M4 — flood reporting

1. Find dates when any JFK, LGA, or Central Park ASOS `p01i` observation exceeds 1 inch.
2. Build the original ±24-hour windows and merge overlaps.
3. Query geocoded 311 rows only inside those windows and retain seven flood-specific descriptors.
4. Deduplicate calls by `unique_key`; count by tract and divide by 13 years.
5. Count unique residential MapPLUTO BBLs intersecting moderate and extreme stormwater; calculate `annual_flooded_lots = 0.09 × moderate + 0.01 × extreme`.
6. Fit the through-origin slope `m = sum(calls × lots) / sum(calls²)`.
7. Calculate `M4_storm = 0` where `lots >= m × calls`; otherwise `abs(lots - m × calls) / (1 + m × calls)`.

The retained descriptors are sewer backup, clogged/flooding catch basin, street flooding, manhole overflow, highway flooding, rain-garden flooding, and excessive basement water. Generic `HEAVY FLOW` and `SLOW LEAK` descriptors are excluded. `M4_total = M4_storm`.

M4 uses stormwater only because it compares rainfall-selected 311 reports with stormwater-flooded lots. A separate Hurricane Sandy audit covered October 26 through November 5, 2012. No selected heavy-rain window overlaps that period and no retained call falls inside it; the largest one-hour ASOS observation was 0.11 inches, below the greater-than-1-inch event trigger. Thus Sandy storm-surge reports do not enter M4 even though coastal surge is not modeled in this metric.

## M5 — subway ridership

Aggregate 2025 monthly ridership by unique `station_complex_id`, divide by 365, and use the complex point location. Sum exposed average-daily ridership. Final components include surge and stormwater only, matching the original metric.

Tidal exposure is omitted and its value under the current point representation is zero. None of the 424 ridership station-complex points intersects the 2050 tidal footprint. An independent check of the current official MTA station/complex metadata also found zero exact point intersections across 445 records, including at-grade, elevated, open-cut, subway, and viaduct structures. Station points represent complex centroids rather than every entrance or track segment; an entrance-level resilience analysis would be a different, more detailed metric.

## M6 — green infrastructure

Combine the four NYC DEP datasets after the API-side `Constructed` filter. Deduplicate by `asset_id`. Use a representative point for every asset—including polygon assets—so the full reported `asset_area` is assigned once and cannot be fragmented across tracts or hazard polygons. Sum exposed asset area. Final components include tidal, surge, and stormwater.

## M7 — remediation sites

Filter to DEC Region 2 and classes:

- `02`: significant threat to public health or the environment;
- `A`: active site;
- `P`: possible contamination;
- `PR`: RCRA corrective-action site.

Class `04` is excluded, along with completed or no-further-action classes. Deduplicate by `program_number`, not geometry, then count exposed sites. Final components include tidal, surge, and stormwater.

## Use-case metric normalization

After each `M*_pre_normalization.csv` is written, its completed `M*_total` is reloaded and percentile-normalized. Zero totals remain zero. Positive totals are ranked only among positive tracts in ascending order, with maximum-rank treatment of ties. The resulting `M*_percentile` field is written with all pre-normalization fields to `01_Data/04_Normalized`. See `NORMALIZATION.md` for the equation, distribution review, validation results, and the decision to retain a second percentile normalization during the later combined-score stage.

## Expected annual flooded residents

Use 2020 PL 94-171 block population and official TIGER block internal points. Within each tract, scale the block counts proportionally so their allocation reproduces the ACS 2021 tract population exactly. Sum the allocated residents whose block point intersects each validated hazard scenario. Tidal is unweighted; surge and stormwater use the common project weights. The result is `Residents_total`, an expected annual exposed-resident factor.

This replaces the legacy building-volume allocation with a leaner and more transparent block-distribution method. It includes group-quarters population and avoids assumptions about occupancy by lot or building. Zero-exposure tracts remain zero; positive totals receive ascending maximum-rank percentiles among positive tracts. See `EQUITY_NORMALIZATION.md` for the full method, tradeoff, and validation.

## Equity metrics

E1, E2, E4, E5, and E6 are written for all 2,325 project tracts before normalization, then reloaded from their published CSVs and assigned project percentiles. The pre-normalization fields are retained unchanged in the normalized files.

### E1 — social vulnerability

Join the 2020 CDC/ATSDR New York tract SVI to project tracts by 11-digit GEOID and retain `RPL_THEMES`, the source-provided overall state percentile. Do not multiply by flooded residents inside E1. CDC `-999` records and the unmatched project tract are explicitly flagged; to preserve the original project's treatment, their E1 value is zero. The affected records remain in `Diagnostics/E1_svi_source_missing.csv`, including 14 with positive ACS 2021 population. Valid source values receive ascending project percentiles; the 98 flagged records remain zero and are excluded from the ranking denominator.

### E2 — public-school floor area per resident

Select public K–12 and public special-education FacDB records, deduplicate by UID, and reduce co-located facilities to one MapPLUTO BBL. Match BBLs to MapPLUTO 26v2 and use the lot's total building floor area.

Remove unusable zero-area/unmatched BBLs separately. Detect high building-area outliers with a one-sided modified z-score on `log(1 + BldgArea)`: `0.6745 × (log_area − median) / MAD`. Values above 3.5 are excluded. The executed threshold is approximately 781,274 square feet and excludes 10 BBLs; every removal is listed in `Diagnostics/E2_school_bbl_exclusions.csv`.

Represent each retained BBL by a point inside the lot, find all positive-population tracts whose 800 m buffer contains it, and distribute its building area among those tracts in proportion to tract population. Sum allocated area and divide by ACS 2021 population. `E2_total` is square feet of accessible public-school floor area per resident. Positive-population tracts receive descending project percentiles, so less service means greater vulnerability; zero-population tracts remain zero.

### E4 — selected human-service centers per 10,000 residents

Use the FacDB subgroups `COMMUNITY CENTERS AND COMMUNITY PROGRAMS`, `WORKFORCE DEVELOPMENT`, and `SENIOR SERVICES`. Deduplicate by UID, retain distinct services at shared coordinates, and remove invalid coordinates. Apply the same 800 m population allocation as E2 with a value of one per center. `E4_total` is the allocated number of centers per 10,000 residents. Positive-population tracts receive descending project percentiles, so less service means greater vulnerability; zero-population tracts remain zero.

### E5 — environmental burden

Use twelve EPA EJSCREEN 2023 New York state percentiles: PM2.5, ozone, diesel PM, air-toxics cancer risk, respiratory hazard, traffic proximity, the pre-1960 housing/lead-paint proxy, Superfund proximity, RMP proximity, hazardous-waste proximity, UST/LUST, and wastewater discharge. The toxic-releases-to-air indicator remains omitted to match the legacy selection. Divide each EPA percentile by 100 and take their equal-weight mean. Higher `E5_total` means greater environmental burden, correcting the reversed direction in the legacy notebook. Complete records receive ascending project percentiles. The 51 incomplete records are all zero-population project tracts and receive zero with an explicit flag.

### E6 — 311 flood-reporting deficit

Reuse M4's annual flooded residential lots and annual flood-related 311 calls. For positive-population tracts, fit the through-origin relation `expected calls = m × annual flooded lots`. Calculate `E6_total = max(0, expected calls − observed calls) / (1 + expected calls)`. Zero-population tracts receive zero. Positive deficits receive ascending project percentiles; zero deficits remain zero and do not enter the ranking denominator.

## Final prioritization index

Combine the normalized metrics using the post-exclusion AHP weights in Supplemental Tables S10-S11. `Va_weighted` is the weighted sum of M1-M7. `Vb_weighted` is the weighted sum of E1, E2, E4, E5, and E6 after multiplying every equity percentile by the common `Residents_percentile` exposure factor. The two completed composites are independently percentile-ranked among positive values, retaining the agreed legacy second normalization. Equation 7 with equal family weights produces `Final_Index_combined = 0.5 × Va_percentile + 0.5 × Vb_percentile`. A final positive-only maximum-rank normalization produces the published `Final_Index`; zero combinations remain zero. See `FINAL_INDEX.md` for the weights, fields, results, and independent audit.
