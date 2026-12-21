# Use-case metric normalization

## Scope and source of the rule

The seven completed use-case metrics are percentile-normalized after their applicable
hazard components have been probability-weighted and summed. The manuscript specifies
percentile normalization; the final legacy combination notebook defines the operational
details for zeros and ties. The project retains that convention exactly.

For metric `Mj`, let `x_i` be tract `i`'s `Mj_total` and let `n+` be the number of tracts
with `x > 0`. The normalized value is:

```text
Mj_percentile = 0                                             when x_i = 0
Mj_percentile = count(x_k > 0 and x_k <= x_i) / n+            when x_i > 0
```

This is the positive-only empirical cumulative distribution with maximum-rank tie
handling. In pandas it is equivalent to applying
`rank(method='max', ascending=True, pct=True)` to the positive totals and assigning zero
to all remaining tracts.

Consequences:

- zero exposure remains exactly zero;
- all positive values are ranked only against other positive values;
- larger metric totals always receive an equal or larger percentile;
- equal totals receive the largest percentile occupied by their tied group;
- the largest positive value equals 1;
- the smallest positive percentile may be greater than `1 / n+` when the smallest value
  is tied.

No logarithm, winsorization, clipping, min-max scaling, z-score, per-capita conversion,
tract-area adjustment, or scenario-by-scenario normalization is applied. All seven
metrics have a positive direction: a larger value means a greater use-case priority for
sensor deployment.

## Reproducibility convention

Each metric notebook first writes its complete `M*_pre_normalization.csv` and GeoPackage.
The notebook then reloads the published CSV and uses it as the normalization input. This
prevents sub-machine-scale differences in in-memory floating-point summation from causing
ties that readers cannot reproduce from the repository file. The pre-normalization files
remain unchanged; normalized outputs are written to `01_Data/04_Normalized`.

Each `M*_normalized.csv` and GeoPackage retains every pre-normalization field and adds one
field, `M*_percentile`. Each output contains the same 2,325 unique 2020 NYC Census tracts.

## Observed metric distributions

The completed run produced the following distributions. Counts and percentile bounds are
generated and independently verified by `02_Python/validate_normalized_outputs.py`.

| Metric | Zero tracts | Positive tracts | Unique positive totals | Tied positive-value groups | Largest tie group | Minimum positive percentile | Maximum |
|---|---:|---:|---:|---:|---:|---:|---:|
| M1 | 2,275 | 50 | 13 | 5 | 18 | 0.320000 | 1.000000 |
| M2 | 330 | 1,995 | 1,402 | 322 | 8 | 0.001003 | 1.000000 |
| M3 | 203 | 2,122 | 2,088 | 30 | 3 | 0.000471 | 1.000000 |
| M4 | 893 | 1,432 | 915 | 199 | 47 | 0.000698 | 1.000000 |
| M5 | 2,227 | 98 | 98 | 0 | 1 | 0.010204 | 1.000000 |
| M6 | 1,700 | 625 | 506 | 55 | 11 | 0.001600 | 1.000000 |
| M7 | 2,203 | 122 | 24 | 11 | 31 | 0.245902 | 1.000000 |

The relatively high starting percentiles for M1 and M7 are not errors. These are sparse,
discrete metrics whose smallest positive totals are shared by many tracts. Maximum-rank
tie handling assigns every tract in each tied group the same percentile at the end of
that group. M5 is also sparse, but its 98 positive totals are all unique.

## Validation

The notebooks validate zero preservation, the `[0, 1]` range, maximum-to-one behavior,
tie equality, and monotonicity before writing files. The independent validator then:

1. verifies 2,325 unique and identical tract identifiers in every output;
2. confirms all pre-normalization fields are numerically unchanged;
3. recomputes every positive percentile from the published pre-normalization CSV;
4. verifies equal raw totals receive equal percentiles;
5. confirms normalized CSV and GeoPackage attributes match; and
6. writes `03_Documentation/NORMALIZATION_VALIDATION.csv`.

## Later combination stage

The normalized use-case metrics will later be combined using the published AHP weights:

```text
M1 0.184   M2 0.183   M3 0.182   M4 0.127
M5 0.116   M6 0.111   M7 0.097
```

These weights sum to 1. The published M1 weight of 0.184 is retained rather than the
legacy notebook's rounded 0.185.

After the weighted use-case score and weighted equity score are calculated, each combined
score will be percentile-normalized again before the final 50/50 combination. This second
normalization is retained to reproduce the legacy implementation, even though it is not
described explicitly in the manuscript equations. It has not yet been implemented in the
individual metric notebooks.
