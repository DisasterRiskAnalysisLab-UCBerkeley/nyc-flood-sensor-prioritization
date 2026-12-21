# Validation report

Validated after executing all use-case notebooks on **2026-12-21**.

## Structural checks

- All eight notebooks executed without an error.
- Every metric output has exactly 2,325 unique `boroct2020` values.
- Every numeric output value is finite and nonnegative.
- Every metric has both a CSV and GeoPackage output.
- M1–M7 inputs are deduplicated by their documented stable keys before scenario aggregation.
- Every use-case metric has separate pre-normalization and normalized CSV and GeoPackage outputs.
- The `01_Data/03_Final` files contain no normalized/ranked field; each corresponding file in `01_Data/04_Normalized` adds one `M*_percentile` field.

## Run results

| Metric | Key input check | Nonzero tracts | Sum of pre-normalization total | Maximum tract total |
|---|---:|---:|---:|---:|
| M1 | 62 plants + 114 substations in NYC | 50 | 2.612 | 1.024 |
| M2 | 601,415 unique eligible lots; 2,440,228 residential units | 1,995 | 27,049.740 | 964.040 |
| M3 | 5,980 unique geocoded full-roadway NYC segments | 2,122 | 7,386,274.492 | 183,258.516 |
| M4 | 17,189 unique calls in NYC; fitted slope 3.624633 lots/call | 1,432 | 551.787909 | 0.907404 |
| M5 | 424 station complexes; 1,246,037,383 annual entries | 98 | 17,522.156915 | 4,048.683014 |
| M6 | 14,225 unique constructed assets | 625 | 22,404.907901 | 1,423.450 |
| M7 | 500 unique API sites; 498 in NYC tracts | 122 | 4.364 | 1.012 |

The sums above are diagnostic aggregates of tract metric values; they are not citywide counts for interpretation where scenario probabilities are applied.

## Specific requested checks

- M1 uses the previously stored HIFLD lineage, reproduced through same-publisher public services with the exact original national plant count.
- M2's invalid `yearbuilt=1` style values are excluded; the executed range is 1800–1960.
- M3 contains no flooded-length multiplication and no manual override.
- M4 retrieves only the needed heavy-rain-window 311 records.
- M3's 2050 tidal diagnostic found 176 unique candidate segments: 133 have a Bridge ID, six more are tunnel-associated, and 37 remain without a source structure flag. The diagnostic was not consolidated into M3.
- M4 contains no selected rain window or retained 311 call during the October 26–November 5, 2012 Sandy audit period.
- M5 has zero exact tidal intersections in both the 424-complex ridership input and the 445-record official MTA structure-metadata check. The diagnostic was not consolidated into M5.
- M7 includes P and excludes 04; only 02/A/P/PR are present.
- Duplicate tract/feature combinations are removed in every scenario aggregation.

The M1–M7 definitions and outputs are therefore frozen for the next project stage. Diagnostic tables remain separate under `03_Documentation/Diagnostics`, and no file in `01_Data/03_Final` was altered by the tidal/Sandy review.

## Use-case normalization validation

All seven metric notebooks were rerun after adding positive-only percentile normalization. Each notebook reloads its published pre-normalization CSV before ranking, so the distributed file is the reproducible source for ties. Zero totals remain zero; positive totals use ascending maximum-rank percentiles among positive tracts only.

The independent `02_Python/validate_normalized_outputs.py` audit passed for every metric. It confirmed:

- the same 2,325 unique tracts in all pre-normalization and normalized outputs;
- no missing, negative, or non-finite totals or percentiles;
- exact agreement with `rank(method='max', pct=True)` on the positive values;
- identical percentiles for equal totals and a maximum percentile of 1;
- pre-normalization attributes remain numerically unchanged; and
- normalized CSV and GeoPackage attributes match.

| Metric | Zero tracts | Positive tracts | Unique positive totals | Tied value groups | Minimum positive percentile | Maximum |
|---|---:|---:|---:|---:|---:|---:|
| M1 | 2,275 | 50 | 13 | 5 | 0.320000 | 1.000000 |
| M2 | 330 | 1,995 | 1,402 | 322 | 0.001003 | 1.000000 |
| M3 | 203 | 2,122 | 2,088 | 30 | 0.000471 | 1.000000 |
| M4 | 893 | 1,432 | 915 | 199 | 0.000698 | 1.000000 |
| M5 | 2,227 | 98 | 98 | 0 | 0.010204 | 1.000000 |
| M6 | 1,700 | 625 | 506 | 55 | 0.001600 | 1.000000 |
| M7 | 2,203 | 122 | 24 | 11 | 0.245902 | 1.000000 |

The machine-readable results are in `03_Documentation/NORMALIZATION_VALIDATION.csv`; the complete method is in `03_Documentation/NORMALIZATION.md`.

## Equity metric validation

Validated after executing the resident notebook and five equity notebooks on **2026-12-21**.

- All six notebooks executed without error.
- Every equity CSV and GeoPackage contains exactly 2,325 unique tracts, EPSG:4326 geometry, no empty geometries, and no missing, non-finite, or negative numeric values.
- E2 and E4 conserve the source service totals during population allocation.
- Zero-population tracts receive zero for the per-capita E2/E4 metrics and the resident-reporting E6 metric.
- Every pre-normalization output has a separately validated normalized CSV and GeoPackage in `01_Data/04_Normalized`.

| Metric | Principal validation | Nonzero tracts | Mean | Maximum |
|---|---|---:|---:|---:|
| Residents | 37,970 unique Census blocks; ACS population conserved exactly within each tract | 1,159 | — | 1,193.978703 |
| E1 | 2,324 NYC source tracts; 98 flagged source-missing/non-applicable project tracts | 2,226 | 0.624191 | 1.000000 |
| E2 | 1,167 retained school BBLs; 147,519,757 square feet allocated exactly | 2,236 | 15.915190 sq ft/resident | 86.513820 |
| E4 | 903 valid unique centers; allocated total equals 903 | 2,026 | 0.934920 centers/10,000 | 8.128433 |
| E5 | 2,274 complete project tracts; 51 incomplete records all have zero population | 2,274 | 0.730722 | 0.864167 |
| E6 | fitted slope 0.131118 calls per expected flooded lot; 431 positive deficits | 431 | 0.025378 | 0.653595 |

E2 excludes 13 BBL records: one unmatched BBL, two nonpositive-area BBLs, and ten high log-area outliers identified by the documented modified-z rule. E4 excludes 58 FacDB records with invalid/zero coordinates. E1 preserves a diagnostic for all 98 source-missing cases, including 14 positive-population tracts; their zero treatment is explicit rather than silent.

The machine-readable independent check is `03_Documentation/Diagnostics/equity_validation_summary.json`; the validation logic is in `02_Python/validate_equity_outputs.py`.

## Resident and equity normalization validation

The independent `02_Python/validate_equity_normalized_outputs.py` audit passed for Residents, E1, E2, E4, E5, and E6. It confirmed exact recomputation of all eligibility rules, ranking directions, maximum-rank ties, unchanged pre-normalization fields, and matching CSV/GeoPackage attributes. It also independently reconstructed every resident component and confirmed that no scenario exposure exceeds the tract population.

| Metric | Eligible tracts | Excluded to zero | Unique eligible values | Largest tie | Minimum nonzero percentile | Tracts at 1 |
|---|---:|---:|---:|---:|---:|---:|
| Residents | 1,159 | 1,166 | 1,158 | 2 | 0.000863 | 1 |
| E1 | 2,227 | 98 | 2,194 | 2 | 0.000449 | 1 |
| E2 | 2,239 | 86 | 2,106 | 6 | 0.000447 | 3 |
| E4 | 2,239 | 86 | 1,403 | 213 | 0.000447 | 213 |
| E5 | 2,274 | 51 | 381 | 25 | 0.000440 | 1 |
| E6 | 431 | 1,894 | 364 | 13 | 0.002320 | 1 |

The archived legacy resident output was compared only as a diagnostic because it used a materially different building-volume allocation. The new block method has 1,159 positive tracts, a Spearman correlation of 0.6632 with the archive, and 45 tracts in common among the respective top 100. These values do not serve as acceptance criteria. The full diagnostic is `03_Documentation/Diagnostics/Residents_legacy_comparison.json`.

Machine-readable normalization results are in `03_Documentation/EQUITY_NORMALIZATION_VALIDATION.csv`; the complete rules and distribution review are in `03_Documentation/EQUITY_NORMALIZATION.md`.

## Final prioritization index validation

The executed `14_Final_Prioritization_Index.ipynb` combines all validated metric percentiles using the published post-exclusion AHP weights. The use-case and resident-adjusted equity weights each sum exactly to one. The completed `Va` and `Vb` composites use the retained positive-only second percentile normalization. Their equal-weight combination is retained as `Final_Index_combined`, and a final positive-only maximum-rank normalization produces `Final_Index`.

The independent `02_Python/validate_final_index.py` audit passed. It reconstructed every contribution from the thirteen normalized input files and confirmed all formulas, ranks, identifiers, ranges, geometries, and serialized attributes. The full CSV and GeoPackage both contain 2,325 unique tracts; their attributes match. The ordered top-100 extract also matches the full output exactly.

| Check | Result |
|---|---:|
| Positive Va tracts | 2,295 |
| Positive Vb tracts | 1,159 |
| Positive final-index tracts | 2,298 |
| Maximum combined index | 0.9799997 |
| Mean combined index | 0.3716635 |
| Maximum normalized final index | 1.0000000 |
| Mean normalized final index | 0.4945097 |
| Unique final-index values | 2,226 |
| Va/Vb percentile correlation | 0.3815 |

The complete method and output dictionary are in `03_Documentation/FINAL_INDEX.md`; the machine-readable audit is `03_Documentation/FINAL_INDEX_VALIDATION.json`.
