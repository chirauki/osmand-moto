# Curvature class calibration

Calibrated against OsmAnd's own extracts (`andorra_europe`, `spain_catalunya_europe`,
downloaded 2026-12-21). Final values, in `osmand_curvature/score.py`:

    WEIGHTS    = ((30, 3.0), (60, 2.2), (100, 1.4), (175, 0.3))   # radius bound m -> weight
    THRESHOLDS = (0.25, 0.45, 0.68, 0.80)                         # lower bounds of classes 1..4

The radius weights had to change (previously `2.0, 1.6, 1.3, 1.0` and thresholds
`0.10, 0.25, 0.45, 0.70`). With the original weights no threshold set met all the
acceptance criteria: CS-340 needs a class 3 threshold <= ~0.64 to be mostly class >= 3,
while Catalunya tertiary+unclassified then has >= 21 % of its km in classes 3+4 (limit 20 %).
Moderate bends (radius 100-175 m), which dominate ordinary Catalunya roads, now weigh
little, while hairpins keep their weight, so mountain passes separate from the rest.
Because the splitter classifies with the same weights and thresholds, calibration was
done on the full pipeline (split included), not on unsplit densities.

## Acceptance

| Check | Required | Measured |
|---|---|---|
| Catalunya tertiary+unclassified (18 478 km), class 3+4 share | 10-20 % | 19.0 % (4.4 + 14.7) |
| same, class 0 share | >= 40 % | 57.8 % |
| Andorra CS-600 (8.2 km), class 4 | >= 80 % | 81.1 % |
| Andorra CG-1 (21.6 km), class 0 | >= 90 % | 99.0 % |
| Andorra CG-2a (3.8 km), class 0 | >= 90 % | 100.0 % |
| Andorra CS-340 (9.8 km), class >= 3 | mostly (> 50 %) | 54.2 % (10.2 + 44.0) |
| Catalunya C-15 (54.0 km), class 0 | >= 90 % | 100.0 % |
| Catalunya C-16 (49.2 km), class 0 | >= 90 % | 99.5 % |

Margins on CS-600 (81 %), CS-340 (54 %) and the 3+4 share (19 %) are thin; they are
single roads or a band edge, so a future change to the splitter or the weights
should re-run this table. Ref values with spaces ("CS 600") are normalised to
"CS-600" when reading the `--report-refs` output; ref lists are split on `;`.

## Km per class, Catalunya, by highway (% of km)

| highway | km | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|---|
| motorway | 2904 | 100.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| trunk | 815 | 99.7 | 0.1 | 0.0 | 0.0 | 0.2 |
| primary | 2817 | 91.8 | 3.1 | 2.1 | 0.8 | 2.1 |
| secondary | 2877 | 83.6 | 5.5 | 3.4 | 1.7 | 5.8 |
| tertiary | 7852 | 64.5 | 10.6 | 7.5 | 3.7 | 13.7 |
| unclassified | 10625 | 52.9 | 16.0 | 10.9 | 4.9 | 15.4 |
| residential | 20656 | 73.0 | 8.8 | 7.0 | 3.0 | 8.2 |
| living_street | 1513 | 77.7 | 5.6 | 5.8 | 2.3 | 8.6 |
| service | 6853 | 55.3 | 8.7 | 10.2 | 5.0 | 20.8 |
| track | 99990 | 27.5 | 15.0 | 14.8 | 8.1 | 34.6 |
| motorway_link | 878 | 82.4 | 5.0 | 4.1 | 1.7 | 6.7 |
| trunk_link | 332 | 79.0 | 7.3 | 4.6 | 1.6 | 7.6 |
| primary_link | 295 | 87.3 | 4.2 | 3.6 | 1.3 | 3.6 |
| secondary_link | 134 | 87.9 | 3.9 | 2.5 | 1.9 | 3.8 |
| tertiary_link | 182 | 88.5 | 3.9 | 3.3 | 0.8 | 3.6 |

Class 4 is over-represented relative to class 3 (the splitter produces mostly clean
tight/not-tight stretches). Tracks are mostly curvy, as expected.

## Runtime (Catalunya, 305 MB pbf, 642 400 roads, 19 306 split ways, 31 409 new ways)

prepass 1.1 s, scoring 114.5 s, merge 12.0 s; about 2 min 8 s wall clock on the
development Mac. Andorra: under 1 s.

## Iterations

1. Original weights, thresholds `0.10/0.25/0.45/0.70`: 35 % of Catalunya
   tertiary+unclassified in classes 3+4 (too generous).
2. Original weights, any thresholds: CS-340 > 50 % in class >= 3 requires class 3
   threshold <= 0.639, which gives 21.9 % (unsplit) to 23 % (split) in classes 3+4. Infeasible.
3. Weights `2.5/2.0/1.2/0.6`, `3.0/2.0/1.0/0.4`: unsplit densities looked feasible, but
   the splitter (which reuses the thresholds) then pushed 3+4 to 22-27 % or cut
   CS-600 into class 2 parts.
4. Weights `3.0/2.2/1.4/0.3`, searched on the full pipeline: `(0.25, 0.45, 0.68, 0.80)`
   met every row (alternatives such as `(0.25, 0.45, 0.66, 0.85)` gave 19.7 % and
   `(0.25, 0.45, 0.70, 0.85)` failed CS-600 with 75 %).

## Reproduce

    python3 -m venv .venv && .venv/bin/pip install -r tools/curvature/requirements.txt
    mkdir -p data && cd data
    curl -LO https://builder.osmand.net/osm-extract/andorra_europe/andorra_europe.pbf
    curl -LO https://builder.osmand.net/osm-extract/spain_catalunya_europe/spain_catalunya_europe.pbf
    cd ../tools/curvature
    for r in andorra_europe:andorra spain_catalunya_europe:catalunya; do
      src=${r%%:*}; n=${r##*:}
      ../../.venv/bin/python -m osmand_curvature ../../data/$src.pbf ../../data/${n}_tagged.pbf \
        --stats ../../data/${n}_stats.json --report-refs ../../data/${n}_refs.json
    done

`*_stats.json` holds km per highway per class (tables above); `*_refs.json` holds km
per class per `ref` for trunk..tertiary (per-road checks). Extract contents change
over time, so numbers will drift slightly with newer extracts.
