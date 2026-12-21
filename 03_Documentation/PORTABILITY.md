# Portable Python environment

## Supported environment

The reproducible environment is defined by the root-level `environment.yml`. It pins
Python 3.12.15 and the complete geospatial and notebook stack to conda-forge versions,
including GDAL 3.13.3, GeoPandas 1.1.4, Pyogrio 0.13.0, Shapely 2.1.2, Pandas 3.0.6,
and NumPy 2.4.6. The `nodefaults` channel marker prevents accidental mixing with the
Anaconda defaults channel.

`02_Python/check_environment.py` verifies package versions, resolves GDAL and PROJ data
directories from the active interpreter, and confirms that OpenFileGDB, GeoPackage,
FlatGeobuf, and GeoJSON drivers are available. The runners exclude user-site packages,
so an unrelated package installed in a user's roaming Python directory cannot leak into
the calculation.

All notebooks locate `02_Python/metric_helpers.py` from the current repository tree.
Inputs, intermediates, outputs, and documentation are addressed relative to the
repository root. The repository may therefore be placed in any local folder as long as
its internal structure is retained.

## Verification against the original environment

A clean-room test copied only source inputs and project code into a different directory;
it did not copy intermediate, final, normalized, or prioritization outputs. The complete
pipeline was run there with the pinned Conda environment and standard `python3` notebook
kernel.

The resulting 55 published CSV and GeoPackage files were compared with the saved QGIS
reference run. The comparison checked file inventory, columns, row counts, tract
identifiers, numerical values, ranks, text fields, coordinate reference systems, and
topological equality of every geometry. All files passed. The largest numerical
difference was `1.7763568394002505e-15`, which is floating-point roundoff and does not
alter any rank or final result. The machine-readable file-level report is
`PORTABLE_ENVIRONMENT_VALIDATION.json`.

## Reproduction

From the repository root:

```text
conda env create -f environment.yml
conda activate nyc-sensor-prioritization
python 02_Python/check_environment.py
python 02_Python/run_pipeline.py
```

The standard run reuses the source files in `01_Data/01_Input`. Use
`python 02_Python/run_pipeline.py --download` to run the acquisition scripts first.
Those scripts preserve existing downloads unless their documented force option is used.
