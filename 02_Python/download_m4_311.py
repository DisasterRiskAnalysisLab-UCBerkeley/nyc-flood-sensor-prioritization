from __future__ import annotations

import argparse
import time
from pathlib import Path

import pandas as pd
import requests


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "01_Data" / "01_Input" / "M4"
RAIN = INPUT / "asos_precip_observations_2010_2022.csv"
WINDOWS = INPUT / "heavy_rain_event_windows.csv"
CALLS = INPUT / "311_flood_calls_heavy_rain_2010_2022.csv"

DESCRIPTORS = [
    "Sewer Backup (Use Comments) (SA)",
    "Catch Basin Clogged/Flooding (Use Comments) (SC)",
    "Street Flooding (SJ)",
    "Manhole Overflow (Use Comments) (SA1)",
    "Highway Flooding (SH)",
    "RAIN GARDEN FLOODING (SRGFLD)",
    "Excessive Water In Basement (WEFB)",
]


def merge_windows(days: pd.DatetimeIndex) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Create and merge the original method's +/- 24 hour windows."""
    raw = sorted((day - pd.Timedelta(days=1), day + pd.Timedelta(days=1)) for day in days)
    merged: list[list[pd.Timestamp]] = []
    for start, end in raw:
        if not merged or start > merged[-1][1]:
            merged.append([start, end])
        else:
            merged[-1][1] = max(merged[-1][1], end)
    return [(start, end) for start, end in merged]


def split_at_2020(windows: list[tuple[pd.Timestamp, pd.Timestamp]]):
    cut = pd.Timestamp("2020-01-01")
    for start, end in windows:
        if start < cut:
            yield "76ig-c548", start, min(end, cut)
        if end > cut:
            yield "erm2-nwe9", max(start, cut), end


def request_page(session: requests.Session, url: str, params: dict) -> list[dict]:
    for attempt in range(6):
        try:
            response = session.get(url, params=params, timeout=120)
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError):
            if attempt == 5:
                raise
            time.sleep(2**attempt)
    raise RuntimeError("unreachable")


def main(force: bool = False) -> None:
    if not force and WINDOWS.exists() and WINDOWS.stat().st_size > 0 and CALLS.exists() and CALLS.stat().st_size > 0:
        print("exists", WINDOWS)
        print("exists", CALLS)
        return
    rain = pd.read_csv(RAIN, usecols=["station", "valid", "p01i"])
    rain["valid"] = pd.to_datetime(rain["valid"], errors="coerce")
    rain["p01i"] = pd.to_numeric(rain["p01i"], errors="coerce")
    event_days = pd.DatetimeIndex(
        rain.loc[rain["p01i"] > 1, "valid"].dt.normalize().dropna().drop_duplicates().sort_values()
    )
    windows = merge_windows(event_days)
    pd.DataFrame(windows, columns=["window_start", "window_end"]).to_csv(
        WINDOWS, index=False
    )

    quoted = ",".join("'" + value.replace("'", "''") + "'" for value in DESCRIPTORS)
    select = "unique_key,created_date,complaint_type,descriptor,latitude,longitude"
    rows: list[dict] = []
    session = requests.Session()
    session.headers["User-Agent"] = "NYC-flood-metrics-research/1.0"

    intervals = list(split_at_2020(windows))
    for number, (dataset, start, end) in enumerate(intervals, start=1):
        where = (
            f"created_date >= '{start:%Y-%m-%dT%H:%M:%S.000}' AND "
            f"created_date <= '{end:%Y-%m-%dT%H:%M:%S.000}' AND "
            f"descriptor IN({quoted}) AND latitude IS NOT NULL AND longitude IS NOT NULL"
        )
        url = f"https://data.cityofnewyork.us/resource/{dataset}.json"
        offset = 0
        while True:
            page = request_page(
                session,
                url,
                {"$select": select, "$where": where, "$limit": 50000, "$offset": offset},
            )
            rows.extend(page)
            if len(page) < 50000:
                break
            offset += len(page)
        print(f"{number}/{len(intervals)} {dataset} {start.date()}..{end.date()}: {len(rows)} cumulative")

    calls = pd.DataFrame(rows)
    if calls.empty:
        raise RuntimeError("The API returned no 311 records for the heavy-rain windows.")
    before = len(calls)
    calls = calls.drop_duplicates(subset="unique_key", keep="first")
    calls = calls.sort_values(["created_date", "unique_key"])
    calls.to_csv(CALLS, index=False)
    print(
        f"Heavy-rain days: {len(event_days)}; merged windows: {len(windows)}; "
        f"311 rows: {before}; unique calls: {len(calls)}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="replace the existing rain-window 311 extract")
    args = parser.parse_args()
    main(args.force)
