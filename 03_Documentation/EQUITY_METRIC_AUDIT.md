# Equity metric audit and lean rebuild plan

## Scope

The five retained equity metrics correspond to manuscript metrics v9, v10, v12, v13, and v14:

| Repository name | Manuscript name | Final AHP weight |
|---|---|---:|
| E1 | Social Vulnerability Index | 0.282 |
| E2 | Public-school floor area per capita | 0.244 |
| E4 | Health and Human Services centers per capita | 0.182 |
| E5 | Environmental Justice Index | 0.147 |
| E6 | Flood-map predictions exceeding flood reports | 0.145 |

The source manuscript defines E2 with an 800 m service radius and says E4 uses a similar method. The retained notebooks use 1,000 m for both. The rebuild should use 800 m because it is the documented, published choice.

This document separates three things that are not always identical in the legacy project:

1. the method described in the manuscript and supplement;
2. the code in the retained notebooks;
3. the CSV values actually merged into the final combined model.

## Cross-cutting findings

- The common geography is NYC 2020 Census tracts (`boroct2020`), with 2,325 rows in the retained tract layer.
- The population denominator is ACS 2021 five-year total population. The legacy file was prepared from subject table S0101.
- E1, E2, and E4 have version drift: the values stored in the final combined GeoPackage cannot be reproduced exactly from the retained notebook state and retained inputs. E5 matches exactly. E6 is traceable from its saved notebook output.
- The final-model E1 and E5 CSVs match the corresponding fields in the final combined GeoPackage to floating-point precision. The locally retained E4 CSV does not match the E4 field used in that combined file.
- Percentile ranking is embedded inside all five legacy equity notebooks. To respect the current project rule of postponing normalization, each rebuilt notebook should preserve and export the raw tract measure first. Source-provided indices, such as CDC's SVI percentile, should be retained as source attributes. Project-level percentile ranking can be performed later in the combination stage.
- All joins should use stable identifiers where available: tract GEOID, facility UID, BBL, and 311 `unique_key`. Exact duplicate identifiers must be removed before spatial aggregation.

## E1 — Social Vulnerability Index

### Legacy definition and implementation

The intended input is the 2020 CDC/ATSDR Social Vulnerability Index for New York census tracts. The notebook selects `RPL_THEMES`, the overall SVI percentile, converts negative/missing values to zero, spatially assigns each SVI polygon to the NYC tract with the largest overlap, and then re-ranks the values within NYC.

The notebook also contains an experimental second variant that multiplies the NYC percentile by flooded residents and re-ranks the product. That variant was not used in the final combined model; flooded residents are applied later during metric combination.

The retained final E1 file contains 2,325 unique percentile values, whereas the current notebook propagates ties. This confirms that the retained E1 file came from a different run or code version.

### Data needed

- [CDC/ATSDR SVI 2020, New York, census tracts](https://www.atsdr.cdc.gov/place-health/php/svi/svi-data-documentation-download.html): `FIPS`/GEOID and `RPL_THEMES`.
- NYC 2020 Census tract identifiers and geometry already stored in the lean project.

### Implemented lean rebuild decision

- Join directly on 11-digit GEOID instead of finding the largest polygon overlap.
- Keep the CDC-provided `RPL_THEMES` value as the pre-normalization E1 measure.
- Do not multiply E1 by flooded residents inside the E1 notebook.
- Preserve CDC null sentinels as missing during validation and export all affected tracts to a diagnostic table. The executed pipeline then assigns zero to preserve the legacy treatment; this affects 98 tracts, including 14 with positive ACS 2021 population, and is therefore explicit rather than silent.
- If an NYC-only percentile is required later, calculate it once in the common normalization stage with explicit tie handling.

## E2 — Public-school floor area per capita

### Legacy definition and implementation

The retained intermediate contains 1,191 unique MapPLUTO tax lots selected through a public-school facility layer and joined to MapPLUTO 23v1.2. The school facility attributes were discarded, so the exact facility filter cannot be reconstructed from this intermediate alone.

The notebook:

1. removes 12 lots with `BldgArea >= 862,100` square feet;
2. represents each retained lot by its centroid;
3. buffers each census tract by 1,000 m;
4. assigns a school's total lot building area across all tract buffers containing that school, proportional to tract population;
5. sums allocated area by tract and divides by tract population;
6. ranks high service availability as low vulnerability.

The 862,100-square-foot threshold is an undocumented outlier cutoff. It removes obvious mixed or incorrectly associated lots, but also removes plausible large public-school campuses. The manuscript specifies an 800 m buffer, not 1,000 m. Recalculating the retained data at both 800 m and 1,000 m does not reproduce the E2 values in the final combined model, confirming version drift rather than a radius-only difference.

### Data needed

- NYC DCP [Facilities Database](https://data.cityofnewyork.us/City-Government/Facilities-Database/ji82-xba5), filtered to public K–12 schools, including public special-education schools if classified as public. Needed fields: `uid`, `facname`, `facdomain`, `facgroup`, `facsubgrp`, `factype`, `bbl`, and geometry.
- MapPLUTO, using `BBL` and `BldgArea` from one documented release.
- ACS 2021 five-year tract total population (`S0101_C01_001E`).
- NYC 2020 Census tracts.

### Implemented lean rebuild decision

- Use the manuscript's 800 m radius.
- Select public schools with explicit FacDB hierarchy fields rather than a text search. Retain the filter table in the notebook output.
- Deduplicate facility records by `uid`; then reduce co-located facilities to one BBL so a shared school campus is not counted repeatedly.
- Join to MapPLUTO by BBL. Use a spatial match only when BBL is absent, and flag those cases.
- Replace the arbitrary cutoff with a one-sided modified z-score on `log(1 + BldgArea)`, using the median/MAD and the conventional 3.5 threshold. Unmatched and nonpositive-area BBLs are handled separately. The executed rule implies an upper threshold of approximately 781,274 square feet, flags 10 high outliers, and records every exclusion by BBL.
- Export allocated school floor area and floor area per resident as the pre-normalization result. Apply vulnerability-direction percentile ranking later.

## E4 — Health and Human Services centers per capita

### Legacy definition and implementation

The notebook input is a 2024-04-05 FacDB-derived file with 2,519 records from the entire `HEALTH AND HUMAN SERVICES` domain. It includes food pantries, legal/intervention services, immigration services, home-delivered meals, and other programs in addition to community, employment, and senior centers. The saved notebook display confirms that some records have empty geometry. Deduplicating exact geometries—including collapsing empty and co-located geometries—leaves 1,713 records; the spatial join uses 1,712 geocoded points. The retained files do not allow the removed records to be separated reliably into empty-geometry and co-location cases.

The notebook buffers tracts by 1,000 m, distributes one facility across all intersecting tract buffers in proportion to population, sums the fractional facility count by tract, divides by population, multiplies by 10,000, and ranks low service availability as high vulnerability.

This implementation is broader than the manuscript, which states that the metric includes community centers, employment centers, and senior centers. The E4 CSV retained locally is also not the E4 version used in the final combined GeoPackage.

### Data needed

- NYC DCP Facilities Database fields `uid`, `facname`, `facdomain`, `facgroup`, `facsubgrp`, `factype`, `datasource`, and geometry.
- ACS 2021 five-year tract total population.
- NYC 2020 Census tracts.

### Implemented lean rebuild decision

- Use 800 m, consistent with the manuscript's instruction to apply the E2 method.
- Restrict the FacDB hierarchy to the intended service categories: `COMMUNITY CENTERS AND COMMUNITY PROGRAMS`, `WORKFORCE DEVELOPMENT`, and `SENIOR SERVICES`. Preserve the exact category list in a small CSV or notebook table.
- Drop missing/empty geometry and report the number removed.
- Deduplicate first by `uid`. For co-located records, keep distinct services only when they have distinct UIDs and service categories; do not deduplicate every shared coordinate indiscriminately.
- Export the population-allocated center count and centers per 10,000 residents before percentile ranking.

## E5 — Environmental burden composite

### Legacy definition and implementation

The input is the 2023 EJSCREEN tract dataset with state percentiles, filtered in QGIS to the five NYC counties. The notebook does not use a single EPA overall index. Instead, it builds an equal-weight composite from 12 raw environmental indicators:

- `PM25`: annual-average fine particulate matter;
- `OZONE`: top-ten daily maximum eight-hour ozone concentration;
- `DSLPM`: diesel particulate matter;
- `CANCER`: lifetime air-toxics cancer risk;
- `RESP`: air-toxics respiratory hazard index;
- `PTRAF`: traffic proximity and volume;
- `PRE1960PCT`: percentage of housing units built before 1960;
- `PNPL`: Superfund/NPL proximity;
- `PRMP`: Risk Management Plan facility proximity;
- `PTSDF`: hazardous-waste facility proximity;
- `UST`: underground and leaking underground storage tanks;
- `PWDIS`: wastewater-discharge toxicity proximity.

The notebook omits EJSCREEN's toxic-releases-to-air indicator (`RSEI_AIR`). It drops a tract if any of the 12 selected fields is missing, leaving 2,274 complete records, recalculates NYC-relative percentiles, averages them, assigns the result to the greatest-overlap NYC tract, and fills all unmatched tracts with zero.

There is a direction error in the retained code: it ranks every raw burden field with `ascending=False`, so a larger environmental burden receives a smaller percentile. The saved E5 file and final combined model contain this reversed version. This is inconsistent with the other equity metrics and with the stated interpretation that larger equity values indicate greater vulnerability.

### Data needed

- The archived 2023 EJSCREEN tract state-percentile dataset, with tract GEOID, the 12 raw fields above, and their `P_*` state-percentile fields.
- NYC 2020 Census tracts.

The 2023 schema is preserved in the [EJSCREEN state-percentile feature service](https://services7.arcgis.com/KZ84uY2reQaAXN4x/ArcGIS/rest/services/EJScreen_State_Percentiles_2023/FeatureServer/0), and the [2023 EJSCREEN technical documentation](https://gem.anl.gov/tool/layers/census_tract_ejscreen/versions/1/metadata.pdf) defines the indicator construction and source vintages.

### Implemented lean rebuild decision

- Retain the same 12 indicators and equal weighting; do not add a new indicator without a substantive reason.
- Join by tract GEOID rather than greatest polygon overlap.
- Correct the direction so greater burden produces a greater E5 value.
- Prefer the provided 2023 state-percentile `P_*` fields and average them after converting to a common 0–1 scale. This is simpler and aligns with the manuscript statement that EPA percentiles are used.
- Do not replace missing populated tracts with zero. Report missingness and leave the composite missing unless a transparent source-supported value is available.

## E6 — Under-reporting of flooding through 311

### Legacy definition and implementation

E6 uses the same inputs already prepared for M4:

- annual expected flooded residential tax lots from the moderate and extreme stormwater maps; and
- annual average flood-related 311 reports during the selected heavy-rain windows.

For positive-population tracts, the notebook fits a through-origin regression:

`expected_311 = m * annual_flooded_lots`

For tracts below the regression line, it calculates the positive reporting deficit:

`raw_underreporting = (expected_311 - observed_311) / (1 + expected_311)`

The notebook then percentile-ranks only the positive deficits and sets all other tracts to zero. The saved run has 420 positive-deficit tracts. The legacy implementation first stores the deficit as a negative number and then multiplies by -1; this can be simplified without changing the result.

### Data needed

No new source download is required. Reuse the validated M4 inputs and intermediates:

- filtered, deduplicated 311 calls and the 13-year denominator;
- moderate and extreme NYC stormwater footprints;
- residential MapPLUTO BBLs;
- ACS population and 2020 tracts.

### Implemented lean rebuild decision

- Use the exact M4 temporal window, 311 descriptors, deduplication, residential-lot filter, and stormwater weights so M4 and E6 remain internally consistent.
- Fit `311 = m * flooded_lots` through the origin as in the legacy method.
- Calculate `max(0, expected_311 - observed_311) / (1 + expected_311)` directly.
- Export this continuous deficit as the pre-normalization E6 result. Apply percentile ranking later.

## Recommended implementation order

1. Reuse the verified 2020 tract and ACS 2021 population files.
2. Download and validate the SVI 2020, FacDB, MapPLUTO, and archived EJSCREEN 2023 inputs.
3. Create one pre-normalization notebook per metric, retaining raw intermediate quantities and explicit exclusion tables.
4. Validate tract coverage, identifiers, duplicates, missing values, geometry validity, and sign/direction.
5. Run a separate common normalization notebook only after the five raw equity outputs have been reviewed.

The proposed changes are deliberately limited: identifier-based joins, the published 800 m radius, explicit facility filters, removal of one undocumented cutoff, correct E5 direction, and clearer missing-data handling. No sensitivity analyses are proposed.
