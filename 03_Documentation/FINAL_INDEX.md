# Final flood-sensor prioritization index

## Method reviewed

The final index follows Equations 5-7 of the paper and the post-exclusion AHP weights in Supplemental Tables S10-S11. The paper defines a use-case composite `Va`, an equity composite `Vb`, and the final index:

`Final_Index = gamma × Va + (1 - gamma) × Vb`

The executed case-study value is `gamma = 0.50`, giving equal importance to the two metric families. The completed `Va` and `Vb` composites receive a second positive-only percentile normalization before the equal-weight combination. The completed combination then receives a final positive-only percentile normalization, as requested for this rebuild.

## Required data

No additional external dataset is required. The notebook reads the thirteen validated tract-level normalized files already in `01_Data/04_Normalized`:

- seven use-case percentiles: M1-M7;
- five equity percentiles: E1, E2, E4, E5, and E6; and
- the flooded-residents percentile.

Every source file contains the same 2,325 unique `boroct2020` identifiers. The final notebook performs one-to-one identifier joins and rejects missing, duplicated, non-finite, or out-of-range percentile values.

## AHP weights

| Use-case metric | Weight | Equity metric | Weight |
|---|---:|---|---:|
| M1 | 0.184 | E1 | 0.282 |
| M2 | 0.183 | E2 | 0.244 |
| M3 | 0.182 | E4 | 0.182 |
| M4 | 0.127 | E5 | 0.147 |
| M5 | 0.116 | E6 | 0.145 |
| M6 | 0.111 |  |  |
| M7 | 0.097 |  |  |
| **Sum** | **1.000** | **Sum** | **1.000** |

The published post-exclusion M1 weight is 0.184. The legacy combination notebook transcribed it as 0.185, causing the use-case weights to sum to 1.001. This rebuild uses the published value; no further rescaling is needed.

## Calculation sequence

### 1. Use-case composite

`Va_weighted = 0.184 M1 + 0.183 M2 + 0.182 M3 + 0.127 M4 + 0.116 M5 + 0.111 M6 + 0.097 M7`

Here each `M` is its already validated metric percentile.

### 2. Resident-adjusted equity composite

Each normalized equity vulnerability value is scaled by the common flooded-residents percentile, consistent with the paper's instruction to scale social-vulnerability metrics by affected residents:

`Ej_resident_adjusted = Ej_percentile × Residents_percentile`

The composite is:

`Vb_weighted = 0.282 E1_resident_adjusted + 0.244 E2_resident_adjusted + 0.182 E4_resident_adjusted + 0.147 E5_resident_adjusted + 0.145 E6_resident_adjusted`

Because `Residents_percentile` is common to all five terms, this is exactly equivalent to:

`Vb_weighted = equity_vulnerability_composite × Residents_percentile`

The notebook calculates both expressions and requires them to agree within floating-point tolerance.

### 3. Retained second normalization

`Va_weighted` and `Vb_weighted` are independently ranked among their positive values in ascending order. Ties receive the maximum occupied rank, and zeros remain zero:

`composite_percentile_i = max-rank(composite_i) / number of positive composite values`

This produces `Va_percentile` and `Vb_percentile`.

### 4. Equal-weight combination

`Final_Index_combined = 0.50 × Va_percentile + 0.50 × Vb_percentile`

`Final_Index_combined` preserves the numerical result of Equation 7 after the retained second normalizations.

### 5. Final percentile normalization and prioritization

Positive `Final_Index_combined` values receive ascending maximum-rank percentiles among the 2,298 positive tracts. The 27 zero values remain zero:

`Final_Index_i = max-rank(Final_Index_combined_i) / number of positive combined values`

Larger values receive higher deployment priority. `priority_rank` is a descending competition rank, so exact ties share a rank. `priority_order` is a unique operational ordering; ties are resolved only by ascending tract ID, avoiding an implicit preference for either metric family.

## Final outputs

The notebook writes:

- `01_Data/05_Prioritization/final_prioritization_index.csv`;
- `01_Data/05_Prioritization/final_prioritization_index.gpkg`; and
- `01_Data/05_Prioritization/final_prioritization_top100.csv`.

The full outputs retain all thirteen input percentiles, each AHP-weighted contribution, the unnormalized composites, the second-stage percentiles, `Final_Index_combined`, the final normalized `Final_Index`, `priority_rank`, and `priority_order`.

### Output fields

| Field pattern / field | Meaning |
|---|---|
| `boroct2020`, `boroname`, `ntaname` | Tract key and official geography labels. |
| `M*_percentile` | Validated normalized use-case inputs. |
| `E*_percentile` | Validated normalized equity-vulnerability inputs. |
| `Residents_percentile` | Validated normalized expected flooded-residents factor. |
| `M*_weighted` | Use-case input multiplied by its AHP weight. |
| `E*_resident_adjusted` | Equity input multiplied by `Residents_percentile`. |
| `E*_weighted` | Resident-adjusted equity input multiplied by its AHP weight. |
| `Va_weighted` | Sum of the seven weighted use-case contributions before the second normalization. |
| `equity_vulnerability_composite` | Weighted sum of the five equity percentiles before applying resident exposure. |
| `Vb_weighted` | Resident-adjusted equity composite before the second normalization. |
| `Va_percentile`, `Vb_percentile` | Positive-only maximum-rank second normalizations. |
| `Final_Index_combined` | Equal-weight combination of the two composite percentiles before final normalization. |
| `Final_Index` | Positive-only maximum-rank percentile of `Final_Index_combined`; zero remains zero. |
| `priority_rank` | Descending competition rank; exact ties share a rank. |
| `priority_order` | Unique reproducible order from 1 to 2,325; final-index ties use tract ID only. |

## Executed results

- Tracts: 2,325.
- Positive `Va_weighted`: 2,295.
- Positive `Vb_weighted`: 1,159.
- Positive `Final_Index`: 2,298.
- Maximum combined index before final normalization: 0.9799997.
- Mean combined index before final normalization: 0.3716635.
- Maximum normalized final index: 1.0000000.
- Minimum positive normalized final index: 0.0004352.
- Mean normalized final index: 0.4945097.
- Unique final-index values: 2,226.
- Pearson correlation between `Va_percentile` and `Vb_percentile`: 0.3815.

The first ten deployment priorities are:

| Order | Tract | Borough | NTA | Combined index | Final percentile |
|---:|---|---|---|---:|---:|
| 1 | 4068700 | Queens | Rego Park | 0.980000 | 1.000000 |
| 2 | 3008500 | Brooklyn | Carroll Gardens-Cobble Hill-Gowanus-Red Hook | 0.972465 | 0.999565 |
| 3 | 1024100 | Manhattan | Washington Heights (South) | 0.971210 | 0.999130 |
| 4 | 4092900 | Queens | College Point | 0.969340 | 0.998695 |
| 5 | 4047900 | Queens | Elmhurst | 0.968196 | 0.998259 |
| 6 | 1002400 | Manhattan | East Village | 0.967485 | 0.997824 |
| 7 | 3111000 | Brooklyn | East New York-New Lots | 0.965241 | 0.997389 |
| 8 | 2011800 | Bronx | Throgs Neck-Schuylerville | 0.964570 | 0.996954 |
| 9 | 4024300 | Queens | Woodside | 0.964147 | 0.996519 |
| 10 | 3121000 | Brooklyn | East New York-City Line | 0.963114 | 0.996084 |

The top 100 contain 36 Queens, 32 Brooklyn, 21 Manhattan, six Staten Island, and five Bronx tracts. These counts are descriptive checks, not quotas or adjustments.

## Independent validation

`02_Python/validate_final_index.py` rebuilds every contribution and composite directly from the thirteen normalized input files. It then checks the final CSV, GeoPackage, and top-100 extract independently. The audit confirms:

- both AHP weight sets sum exactly to one;
- all formulas reproduce to numerical tolerance;
- the resident-adjusted equity formula is algebraically consistent;
- the second normalizations use the documented positive-only maximum-rank rule;
- `Final_Index_combined` is exactly the gamma-weighted combination;
- `Final_Index` is exactly the positive-only maximum-rank percentile of that combination;
- all 2,325 tract identifiers and geometries are present once;
- all numeric values are finite and within their expected ranges;
- competition ranks and deterministic orders reproduce exactly;
- CSV and GeoPackage attributes match; and
- the top-100 extract exactly matches orders 1-100 in the full output.

The machine-readable audit is `FINAL_INDEX_VALIDATION.json`; the top-20 review table is `FINAL_INDEX_TOP20.csv`.

