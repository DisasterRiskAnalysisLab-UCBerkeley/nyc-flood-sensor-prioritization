from __future__ import annotations

from pathlib import Path

import nbformat as nbf


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "02_Python" / "14_Final_Prioritization_Index.ipynb"


def code(source: str):
    return nbf.v4.new_code_cell(source)


def markdown(source: str):
    return nbf.v4.new_markdown_cell(source)


cells = [
    markdown(
        "# Final flood-sensor prioritization index\n\n"
        "This notebook combines the seven normalized use-case metrics and five normalized "
        "equity metrics using the post-exclusion AHP weights in Tables S10-S11. It follows "
        "Equations 5-7 of the paper, with the retained legacy decision to percentile-rank "
        "the completed use-case and equity composites before their final equal-weight "
        "combination."
    ),
    markdown(
        "## Method and inputs\n\n"
        "All required data are already represented by the validated files in "
        "`01_Data/04_Normalized`; no additional external dataset is needed. The use-case "
        "composite is the AHP-weighted sum of `M1_percentile` through `M7_percentile`. "
        "For equity, each vulnerability percentile is multiplied by the common "
        "`Residents_percentile` exposure factor and its AHP weight. Because the resident "
        "factor is common to all five terms, this is algebraically identical to multiplying "
        "the weighted equity-vulnerability composite by the resident factor.\n\n"
        "Both completed composites are then percentile-ranked among their positive values "
        "using maximum-rank tie handling; zeros remain zero. Their equal-weight combination "
        "uses gamma = 0.50 and is stored as `Final_Index_combined`. That completed value is "
        "then percentile-ranked once more to produce the published `Final_Index`; zeros again "
        "remain zero."
    ),
    code(
        """from pathlib import Path
import sys

_cwd = Path.cwd().resolve()
_candidates = [_cwd, _cwd / '02_Python'] + [parent / '02_Python' for parent in _cwd.parents]
PYTHON_DIR = next((path for path in _candidates if (path / 'metric_helpers.py').is_file()), None)
if PYTHON_DIR is None:
    raise RuntimeError('Could not locate 02_Python/metric_helpers.py; keep the repository structure intact.')
if str(PYTHON_DIR) not in sys.path:
    sys.path.insert(0, str(PYTHON_DIR))

from portable_env import configure_geospatial_environment
configure_geospatial_environment()

import geopandas as gpd
import numpy as np
import pandas as pd

from metric_helpers import ROOT, NORMALIZED, canonical_tract, load_tracts

OUTPUT = ROOT / '01_Data' / '05_Prioritization'
OUTPUT.mkdir(parents=True, exist_ok=True)

M_WEIGHTS = {
    'M1': 0.184,
    'M2': 0.183,
    'M3': 0.182,
    'M4': 0.127,
    'M5': 0.116,
    'M6': 0.111,
    'M7': 0.097,
}
E_WEIGHTS = {
    'E1': 0.282,
    'E2': 0.244,
    'E4': 0.182,
    'E5': 0.147,
    'E6': 0.145,
}
GAMMA = 0.50

assert np.isclose(sum(M_WEIGHTS.values()), 1.0)
assert np.isclose(sum(E_WEIGHTS.values()), 1.0)
assert 0.0 <= GAMMA <= 1.0
M_WEIGHTS, E_WEIGHTS, GAMMA"""
    ),
    code(
        """def load_percentile(metric: str) -> pd.DataFrame:
    path = NORMALIZED / f'{metric}_normalized.csv'
    if not path.exists():
        raise FileNotFoundError(path)
    column = f'{metric}_percentile'
    frame = pd.read_csv(path, dtype={'boroct2020':'string'}, usecols=['boroct2020', column])
    frame['boroct2020'] = canonical_tract(frame['boroct2020'])
    frame[column] = pd.to_numeric(frame[column], errors='raise')
    assert len(frame) == 2325
    assert frame['boroct2020'].is_unique
    assert frame[column].between(0.0, 1.0).all()
    assert np.isfinite(frame[column]).all()
    return frame

result = load_tracts()[['boroct2020','boroname','ntaname','geometry']].copy()
for metric in [*M_WEIGHTS, *E_WEIGHTS, 'Residents']:
    result = result.merge(load_percentile(metric), on='boroct2020', how='left', validate='one_to_one')

percentile_columns = [f'{metric}_percentile' for metric in [*M_WEIGHTS, *E_WEIGHTS, 'Residents']]
assert not result[percentile_columns].isna().any().any()
assert len(result) == 2325 and result['boroct2020'].is_unique
result[percentile_columns].describe().T"""
    ),
    markdown(
        "## AHP-weighted composites\n\n"
        "The published post-exclusion weights are used without further rescaling. The "
        "paper reports 0.184 for M1; this corrects the legacy notebook's 0.185 transcription, "
        "which caused its use-case weights to sum to 1.001."
    ),
    code(
        """for metric, weight in M_WEIGHTS.items():
    result[f'{metric}_weighted'] = result[f'{metric}_percentile'] * weight
result['Va_weighted'] = result[[f'{metric}_weighted' for metric in M_WEIGHTS]].sum(axis=1)

for metric, weight in E_WEIGHTS.items():
    result[f'{metric}_resident_adjusted'] = (
        result[f'{metric}_percentile'] * result['Residents_percentile']
    )
    result[f'{metric}_weighted'] = result[f'{metric}_resident_adjusted'] * weight

result['equity_vulnerability_composite'] = sum(
    result[f'{metric}_percentile'] * weight for metric, weight in E_WEIGHTS.items()
)
result['Vb_weighted'] = result[[f'{metric}_weighted' for metric in E_WEIGHTS]].sum(axis=1)

np.testing.assert_allclose(
    result['Vb_weighted'],
    result['equity_vulnerability_composite'] * result['Residents_percentile'],
    rtol=0.0, atol=1e-15,
)
result[['Va_weighted','equity_vulnerability_composite','Vb_weighted']].describe().T"""
    ),
    markdown(
        "## Retained second normalization and final index\n\n"
        "The paper's equations use the weighted composites directly. The existing project "
        "workflow subsequently percentile-ranked both completed composites; that retained "
        "choice is applied here once to `Va_weighted` and once to `Vb_weighted`."
    ),
    code(
        """def positive_max_rank(values: pd.Series) -> pd.Series:
    values = pd.to_numeric(values, errors='raise')
    output = pd.Series(0.0, index=values.index, dtype='float64')
    positive = values.gt(0.0)
    if positive.any():
        output.loc[positive] = values.loc[positive].rank(method='max', pct=True)
    return output

result['Va_percentile'] = positive_max_rank(result['Va_weighted'])
result['Vb_percentile'] = positive_max_rank(result['Vb_weighted'])
result['Final_Index_combined'] = GAMMA * result['Va_percentile'] + (1.0 - GAMMA) * result['Vb_percentile']
result['Final_Index'] = positive_max_rank(result['Final_Index_combined'])

# Equal final-index values share the same competition rank. A separate deterministic
# order breaks ties only by tract ID so an operational top-N list is reproducible.
result['priority_rank'] = result['Final_Index'].rank(method='min', ascending=False).astype('int64')
ordered_ids = result.sort_values(
    ['Final_Index','boroct2020'], ascending=[False, True], kind='mergesort'
)['boroct2020']
priority_order = pd.Series(np.arange(1, len(result) + 1), index=ordered_ids.array)
result['priority_order'] = result['boroct2020'].map(priority_order).astype('int64')

assert result['Final_Index'].between(0.0, 1.0).all()
assert result['priority_order'].sort_values().tolist() == list(range(1, 2326))
result[['Va_weighted','Va_percentile','Vb_weighted','Vb_percentile','Final_Index_combined','Final_Index']].describe().T"""
    ),
    code(
        """# Internal formula and tie checks before serialization.
expected_va = sum(result[f'{metric}_percentile'] * weight for metric, weight in M_WEIGHTS.items())
expected_vulnerability = sum(result[f'{metric}_percentile'] * weight for metric, weight in E_WEIGHTS.items())
expected_vb = expected_vulnerability * result['Residents_percentile']
np.testing.assert_allclose(result['Va_weighted'], expected_va, rtol=0.0, atol=1e-15)
np.testing.assert_allclose(result['Vb_weighted'], expected_vb, rtol=0.0, atol=1e-15)
np.testing.assert_allclose(
    result['Final_Index_combined'], 0.5 * result['Va_percentile'] + 0.5 * result['Vb_percentile'],
    rtol=0.0, atol=1e-15,
)
for value_col, percentile_col in [
    ('Va_weighted','Va_percentile'),
    ('Vb_weighted','Vb_percentile'),
    ('Final_Index_combined','Final_Index'),
]:
    positive = result[value_col].gt(0)
    assert result.loc[~positive, percentile_col].eq(0.0).all()
    assert result.loc[positive].groupby(value_col)[percentile_col].nunique().max() == 1
    assert np.isclose(result.loc[positive, percentile_col].max(), 1.0)
assert np.isfinite(result.select_dtypes(include='number').to_numpy()).all()
assert result.geometry.notna().all() and (~result.geometry.is_empty).all()
print('All notebook formula, range, tie, geometry, and coverage checks passed.')"""
    ),
    markdown(
        "## Write final products\n\n"
        "The full CSV and GeoPackage are stored in stable tract-ID order and contain all "
        "input percentiles, contribution fields, composites, the final index, a shared "
        "competition rank, and a unique deterministic order. The separate top-100 CSV is "
        "sorted by deployment priority."
    ),
    code(
        """output = result.sort_values('boroct2020').reset_index(drop=True)
csv_path = OUTPUT / 'final_prioritization_index.csv'
gpkg_path = OUTPUT / 'final_prioritization_index.gpkg'
top_path = OUTPUT / 'final_prioritization_top100.csv'

pd.DataFrame(output.drop(columns='geometry')).to_csv(csv_path, index=False)
if gpkg_path.exists():
    gpkg_path.unlink()
output.to_file(gpkg_path, layer='prioritization', driver='GPKG')
pd.DataFrame(
    output.sort_values('priority_order').head(100).drop(columns='geometry')
).to_csv(top_path, index=False)

summary = pd.Series({
    'tracts': len(output),
    'positive_Va': int(output['Va_weighted'].gt(0).sum()),
    'positive_Vb': int(output['Vb_weighted'].gt(0).sum()),
    'positive_final_index': int(output['Final_Index'].gt(0).sum()),
    'maximum_final_index_combined': float(output['Final_Index_combined'].max()),
    'maximum_final_index': float(output['Final_Index'].max()),
    'mean_final_index_combined': float(output['Final_Index_combined'].mean()),
    'mean_final_index': float(output['Final_Index'].mean()),
    'unique_final_index_values': int(output['Final_Index'].nunique()),
    'Va_Vb_percentile_correlation': float(output['Va_percentile'].corr(output['Vb_percentile'])),
})
summary"""
    ),
    code(
        """display_columns = [
    'priority_order','priority_rank','boroct2020','boroname','ntaname',
    'Va_percentile','Vb_percentile','Final_Index_combined','Final_Index'
]
output.sort_values('priority_order')[display_columns].head(20)"""
    ),
]

notebook = nbf.v4.new_notebook(cells=cells)
notebook["metadata"]["kernelspec"] = {
    "display_name": "Python 3 (portable Conda)",
    "language": "python",
    "name": "python3",
}
notebook["metadata"]["language_info"] = {"name": "python", "version": "3.12"}
nbf.write(notebook, OUT)
print(f"wrote {OUT}")

