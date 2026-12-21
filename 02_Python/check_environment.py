from __future__ import annotations

import json
import platform
import sys

from portable_env import configure_geospatial_environment, required_driver_status

EXPECTED = {
    "python": "3.12.15",
    "gdal": "3.13.3",
    "geopandas": "1.1.4",
    "numpy": "2.4.6",
    "pandas": "3.0.6",
    "pyarrow": "25.0.1",
    "pyogrio": "0.13.0",
    "requests": "2.34.2",
    "shapely": "2.1.2",
    "nbformat": "5.11.1",
    "nbclient": "0.11.0",
    "ipykernel": "7.4.0",
    "jupyter_client": "8.10.0",
}


def main() -> None:
    paths = configure_geospatial_environment()
    import geopandas
    import ipykernel
    import jupyter_client
    import nbclient
    import nbformat
    import numpy
    import pandas
    import pyarrow
    import pyogrio
    import requests
    import shapely

    drivers = required_driver_status()
    missing = [name for name, mode in drivers.items() if mode is None]
    if missing:
        raise RuntimeError(f"Required GDAL drivers are unavailable: {missing}")
    report = {
        "python_executable": sys.executable,
        "python_version": platform.python_version(),
        "gdal_version": pyogrio.__gdal_version_string__,
        "gdal_proj_paths": paths,
        "drivers": drivers,
        "packages": {
            "geopandas": geopandas.__version__,
            "numpy": numpy.__version__,
            "pandas": pandas.__version__,
            "pyarrow": pyarrow.__version__,
            "pyogrio": pyogrio.__version__,
            "requests": requests.__version__,
            "shapely": shapely.__version__,
            "nbformat": nbformat.__version__,
            "nbclient": nbclient.__version__,
            "ipykernel": ipykernel.__version__,
            "jupyter_client": jupyter_client.__version__,
        },
    }
    print(json.dumps(report, indent=2))
    observed = {
        "python": report["python_version"],
        "gdal": report["gdal_version"],
        **report["packages"],
    }
    mismatches = {
        name: {"expected": expected, "observed": observed.get(name)}
        for name, expected in EXPECTED.items()
        if observed.get(name) != expected
    }
    if mismatches:
        raise RuntimeError(f"Environment does not match environment.yml: {mismatches}")


if __name__ == "__main__":
    main()

