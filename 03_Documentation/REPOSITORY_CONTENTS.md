# Repository contents and exclusions

The GitHub repository is intentionally a lean research-code package rather than a
second data archive. The local working directory may contain all downloaded and
generated files, while `.gitignore` determines the smaller publication inventory.

## Included in Git

- all Python source files and the 15 executed notebooks;
- the pinned Conda environment and supporting package list;
- all method, source, decision, and validation documentation;
- machine-readable input manifests and hashes;
- the two compact M1 HIFLD NYC subsets, retained because the project deliberately
  uses the stored M1 snapshot;
- all pre-normalization, normalized, and final CSV outputs, including the top-100
  prioritization extract.

This inventory preserves the complete methods and the numerical results used by the
project while remaining small enough for an ordinary Git clone.

## Excluded from Git but retained locally

- downloaded inputs other than M1 (`01_Data/01_Input`);
- reproducible spatial caches (`01_Data/02_Intermediate`);
- GeoPackage outputs in `03_Final`, `04_Normalized`, and `05_Prioritization`.

The input acquisition scripts recreate the excluded source-data tree. The notebooks
recreate all intermediate files and GeoPackages. GeoPackage attributes duplicate the
versioned CSV results; their geometry comes from the documented 2020 Census-tract
source. Independent validators confirm CSV/GeoPackage attribute agreement.

No excluded file is deleted by `.gitignore`; exclusions affect only what Git tracks.

## Fresh-clone workflow

From the repository root, after creating and activating the environment:

```text
python 02_Python/run_pipeline.py --download
```

The ordered runner checks the environment, downloads the common and use-case inputs,
retrieves the filtered 311 calls, builds and validates M1–M7, downloads the equity
inputs, then builds and validates Residents, E1, E2, E4, E5, E6, and the final index.

The versioned CSVs and the portability report preserve the validated 2026-12-20/21
reference results. A later live download may legitimately change if a source agency
revises a mutable API dataset; retrieval dates, filters, URLs, and reference hashes are
documented so such changes are explicit rather than silent.
