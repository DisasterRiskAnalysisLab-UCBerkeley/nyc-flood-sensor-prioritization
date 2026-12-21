from __future__ import annotations

import os
import site
import sys
from pathlib import Path


def configure_geospatial_environment() -> dict[str, str]:
    """Locate GDAL/PROJ data inside the active Python environment.

    Conda activation normally sets these variables, but notebook applications and
    `conda run` do not do so consistently on Windows. Resolving them from the active
    interpreter keeps the project independent of installation and repository paths.
    When the active interpreter contains GDAL/PROJ data, its locations take precedence
    over stale activation variables from another Python installation.
    """
    os.environ.setdefault("PYTHONNOUSERSITE", "1")
    user_site = Path(site.getusersitepackages()).resolve()
    sys.path[:] = [
        entry
        for entry in sys.path
        if not entry or Path(entry).resolve() != user_site
    ]

    prefix = Path(sys.prefix).resolve()
    executable_dir = Path(sys.executable).resolve().parent
    binary_paths = (executable_dir, prefix / "Scripts", prefix / "Library" / "bin")
    existing_path = os.environ.get("PATH", "").split(os.pathsep)
    prepend = [str(path) for path in binary_paths if path.exists() and str(path) not in existing_path]
    os.environ["PATH"] = os.pathsep.join(prepend + existing_path)
    candidates = {
        "GDAL_DATA": (prefix / "Library" / "share" / "gdal", prefix / "share" / "gdal"),
        "PROJ_DATA": (prefix / "Library" / "share" / "proj", prefix / "share" / "proj"),
    }
    resolved: dict[str, str] = {}
    for variable, paths in candidates.items():
        match = next((path for path in paths if path.exists()), None)
        if match is not None:
            os.environ[variable] = str(match)
            resolved[variable] = str(match)
        elif os.environ.get(variable):
            resolved[variable] = os.environ[variable]
    os.environ.setdefault("OGR_GEOJSON_MAX_OBJ_SIZE", "0")
    return resolved


def required_driver_status() -> dict[str, str | None]:
    configure_geospatial_environment()
    from pyogrio import list_drivers

    drivers = list_drivers()
    required = ("OpenFileGDB", "GPKG", "FlatGeobuf", "GeoJSON")
    return {name: drivers.get(name) for name in required}

