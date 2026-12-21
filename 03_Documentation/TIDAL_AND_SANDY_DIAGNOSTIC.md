# Tidal intersections for M3/M5 and Hurricane Sandy audit for M4

Diagnostic run: 2026-12-21. These results were **not** added to the final metric files.

## Scope and hazard layer

The tidal check uses the same cached `tidal.fgb` layer prepared by the project: NYC Department of City Planning's **future high tide 2050** layer. It maps projected mean higher high water with sea-level rise. It is a two-dimensional ground-plane flood extent; it does not encode road-deck, bridge, tunnel, platform, or entrance elevation.

Official metadata: <https://www.nyc.gov/assets/planning/download/pdf/data-maps/open-data/slr_metadata.pdf>

## M3 — AADT road segments

### Exact calculation using the current M3 rules

The diagnostic repeats M3's existing data filters and deduplication:

- 2019 NYSDOT AADT;
- `FullCount = Y`;
- NYC counties only;
- valid nonnegative AADT;
- unique segment key: `DOT_ID + RCStation + FROM_MEASURE + TO_MEASURE`;
- duplicate linework dissolved by segment key;
- no flooded-length multiplier;
- within a tract, each segment is counted once if it intersects the tidal polygon.

Results:

| Result | Value |
|---|---:|
| Unique road segments with a 2D tidal intersection | 176 |
| Unique-segment AADT sum (diagnostic only) | 10,757,710 |
| Segment–tract pairs with a 2D intersection | 200 |
| Census tracts with at least one intersecting pair | 99 |
| Tract-level raw AADT sum | 12,168,578 |

The tract-level sum is larger than the citywide unique-segment sum because the established M3 method counts a segment once in every tract it crosses. It is not a separate traffic estimate.

### Vertical/structure screen

I re-read the official full NYSDOT 2019 Traffic Data Viewer geodatabase so the candidate records could be checked against its `BIN` field, whose published alias is **Bridge ID**.

| Screen | Segments | Share of 176 | AADT sum |
|---|---:|---:|---:|
| NYSDOT Bridge ID present | 133 | 75.6% | 9,700,480 |
| No Bridge ID, but the name/description explicitly identifies a tunnel or tunnel approach | 6 | 3.4% | 455,451 |
| No structure flag in this source; requires grade review | 37 | 21.0% | 601,779 |

Thus, **139 of 176 raw intersections (79.0%) and 94.4% of the naïvely summed AADT are already identified as bridge- or tunnel-associated**. A 2D polygon intersection is not evidence that the traveled surface itself is tidally inundated for those records.

The remaining 37 are not all artifacts. Several strong intersections are ordinary low-lying local streets in known tidal areas, for example:

| Road | Approximate line inside tidal polygon | Share of segment |
|---|---:|---:|
| Tarlton Street | 372 m | 78% |
| 1st Street (Rau Court–104th Street) | 335 m | 99% |
| 99th Street (165th–160th Avenue) | 369 m | 39% |
| Brookville Boulevard | 373 m | 7% |
| South Street | 338 m | 13% |
| Burlingham Court | 186 m | 64% |
| 160th Avenue | 155 m | 28% |
| Fox Beach Avenue | 153 m | 25% |

These show that M3 has genuine ground-level tidal intersections as well as grade-separated false positives. However, “no Bridge ID” is not proof that a road is at grade, and several small intersections are only boundary touches or expressway ramps. The present AADT source has no road-deck elevation field, so the lean and defensible conclusion is:

> Do not consolidate the raw M3 tidal count yet. If tidal exposure is later added, first exclude bridge-identified and tunnel-associated records and review the remaining 37 candidates for grade. The diagnostic list preserves every candidate and its screen status.

Official NYSDOT sources:

- Traffic Data Viewer: <https://www.dot.ny.gov/tdv>
- AADT service schema (`BIN` alias `Bridge ID`): <https://gisportalny.dot.ny.gov/hostingny/rest/services/Roadways/Traffic_Monitoring/MapServer/1>

## M5 — subway station-complex ridership

### Current ridership points

The project has 424 unique 2025 station-complex ridership points. Exact point-in-polygon testing against the tidal layer found:

- intersecting station-complex points: **0**;
- tidal average daily ridership: **0**.

### Independent check with MTA structure metadata

The current official MTA station/complex table contains 445 station-complex points and a `Structure Type` field. It also produced **0 exact tidal intersections**.

Nearest station-complex centroids:

| Station | Structure | Distance to tidal polygon |
|---|---|---:|
| Richmond Valley (SIR) | Open Cut | 17.0 ft |
| Tottenville (SIR) | At Grade | 33.6 ft |
| Howard Beach–JFK Airport (A) | At Grade | 91.7 ft |
| Broad Channel (A, S) | At Grade | 96.1 ft |
| Roosevelt Island (M) | Subway | 148.0 ft |
| Smith–9 Streets (F, G) | Viaduct | 157.3 ft |

Six metadata points are within 50 m and eight are within 100 m, but none is inside the polygon. Therefore the elevated/viaduct concern does not alter the current point-based result: **M5's tidal component is exactly zero**.

Important limitation: the MTA location is the station-complex centroid, not every entrance, stair, platform, or track segment. An entrance-level resilience study could differ, but that would be a different and more detailed metric than the current lean M5 definition.

Official MTA dataset: <https://data.ny.gov/Transportation/MTA-Subway-Stations-and-Complexes/5f5g-n3cz>

## M4 — Hurricane Sandy audit

M4 retains 311 calls only when their timestamps fall within merged ±24-hour windows around an ASOS observation with one-hour precipitation greater than 1 inch. I audited October 26 through November 5, 2012, a wider period than Sandy's October 29 impact on New York City.

Results:

| Check | Result |
|---|---:|
| Selected heavy-rain windows overlapping audit period | 0 |
| Retained M4 311 calls in audit period | 0 |
| Highest one-hour `p01i` at JFK during audit period | 0.09 in |
| Highest one-hour `p01i` at LaGuardia during audit period | 0.04 in |
| Highest one-hour `p01i` at Central Park during audit period | 0.11 in |
| Nearest retained call before audit period | 2012-09-18 23:55 |
| Nearest retained call after audit period | 2013-05-07 00:00 |

The only 2012 M4 event windows are June 24–26, July 17–19, August 9–11, and September 17–19. Consequently, **no Sandy storm-surge call is present in the retained M4 input**. There is nothing to remove or consolidate.

Sandy's New York City impact on October 29, 2012 was dominated by storm surge; the National Weather Service reports a maximum storm tide at The Battery around 9:30 p.m. that day. Source: <https://www.weather.gov/media/phi/reports/Sandy_for_Web.pdf>

## Files created

All files are diagnostic and live under `03_Documentation/Diagnostics`; nothing under `01_Data/03_Final` was changed.

- `M3_tidal_candidates.csv`: 176 unique segments, road descriptions, Bridge ID, intersection length, and objective structure screen.
- `M3_tidal_by_tract_nonzero.csv`: the 99 nonzero tract results under the current M3 intersection/counting rules.
- `M5_nearest_stations_to_tidal.csv`: 25 closest official MTA station-complex points with structure type and distance.
- `M4_Sandy_audit.csv`: reproducible timestamp audit summary.
