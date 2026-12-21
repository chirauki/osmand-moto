# Curvature class calibration

Calibrated against OsmAnd's own extracts (`andorra_europe`, `spain_catalunya_europe`,
downloaded 2026-12-21). Final values, in `osmand_curvature/score.py`:

    WEIGHTS    = ((30, 3.0), (60, 2.2), (100, 1.4), (175, 0.3))   # radius bound m -> weight
    THRESHOLDS = (0.25, 0.50, 0.66, 0.82)                         # lower bounds of classes 1..4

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
| Catalunya tertiary+unclassified (18 478 km), class 3+4 share | 10-20 % | 19.3 % (5.8 + 13.5) |
| same, class 0 share | >= 40 % | 57.9 % |
| Andorra CS-600 (8.2 km), class 4 | >= 80 % | 81.6 % |
| Andorra CG-1 (21.6 km), class 0 | >= 90 % | 99.0 % |
| Andorra CG-2a (3.8 km), class 0 | >= 90 % | 100.0 % |
| Andorra CS-340 (9.8 km), class >= 3 | mostly (> 50 %) | 52.0 % (17.1 + 34.9) |
| Catalunya C-15 (54.0 km), class 0 | >= 90 % | 100.0 % |
| Catalunya C-16 (49.2 km), class 0 | >= 90 % | 99.5 % |

Margins on CS-600 (82 %), CS-340 (52 %) and the 3+4 share (19.3 %) are thin; they are
single roads or a band edge, so a future change to the splitter or the weights
should re-run this table. Ref values with spaces ("CS 600") are normalised to
"CS-600" when reading the `--report-refs` output; ref lists are split on `;`.

## Km per class, Catalunya, by highway (% of km)

| highway | km | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|---|
| motorway | 2904 | 100.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| trunk | 815 | 99.7 | 0.1 | 0.0 | 0.0 | 0.2 |
| primary | 2817 | 91.8 | 4.1 | 1.1 | 0.9 | 2.1 |
| secondary | 2877 | 83.5 | 6.5 | 2.3 | 2.5 | 5.1 |
| tertiary | 7852 | 64.5 | 13.3 | 4.6 | 4.9 | 12.7 |
| unclassified | 10625 | 53.0 | 19.8 | 6.7 | 6.4 | 14.1 |
| residential | 20656 | 73.0 | 10.6 | 4.7 | 3.9 | 7.8 |
| living_street | 1513 | 77.6 | 6.9 | 4.0 | 3.2 | 8.3 |
| service | 6853 | 55.4 | 11.1 | 6.8 | 6.7 | 20.0 |
| track | 99990 | 27.6 | 19.2 | 9.8 | 10.7 | 32.7 |
| motorway_link | 878 | 82.5 | 6.1 | 2.7 | 2.4 | 6.3 |
| trunk_link | 332 | 79.0 | 8.4 | 3.3 | 2.0 | 7.3 |
| primary_link | 295 | 87.3 | 4.9 | 2.5 | 1.9 | 3.4 |
| secondary_link | 134 | 87.9 | 4.4 | 1.9 | 2.2 | 3.6 |
| tertiary_link | 182 | 88.5 | 4.6 | 2.3 | 1.2 | 3.4 |

Class 4 is over-represented relative to class 3 (the splitter produces mostly clean
tight/not-tight stretches). Tracks are mostly curvy, as expected.

## Runtime (Catalunya, 305 MB pbf, 642 400 roads, 18 319 split ways, 28 903 new ways)

prepass 1.0 s, scoring 106.7 s, merge 10.9 s; about 1 min 59 s wall clock on the
development Mac. Andorra: under 1 s.

## Cut placement

Boundaries between classes are placed at the sharpest step edge of the bend weights
(`split._refine`, 100 m means either side, searched within half a window of the
smoothed-class boundary) instead of the midpoint of the smoothed ramp. With the
calibrated asymmetric thresholds the ramp midpoint landed 65 m early on a
600 m straight followed by hairpins (test_split.py requires <= 50 m); the refined cut
lands at 585 m, an offset of 15 m (measured with `test_straight_then_hairpins_one_cut`
geometry; 900 m straight: 885 m). The thresholds were re-tuned after this change
because the splitter shares them (class 4 on CS-600 fell to 78.6 % with the old
`0.25, 0.45, 0.68, 0.80`).

## Iterations

1. Original weights, thresholds `0.10/0.25/0.45/0.70`: 35 % of Catalunya
   tertiary+unclassified in classes 3+4 (too generous).
2. Original weights, any thresholds: CS-340 > 50 % in class >= 3 requires class 3
   threshold <= 0.639, which gives 21.9 % (unsplit) to 23 % (split) in classes 3+4. Infeasible.
3. Weights `2.5/2.0/1.2/0.6`, `3.0/2.0/1.0/0.4`: unsplit densities looked feasible, but
   the splitter (which reuses the thresholds) then pushed 3+4 to 22-27 % or cut
   CS-600 into class 2 parts.
4. Weights `3.0/2.2/1.4/0.3` with the midpoint splitter, searched on the full pipeline:
   `(0.25, 0.45, 0.68, 0.80)` met every row, but needed a 65 m cut tolerance (see above).
5. Same weights with the step-edge splitter: the previous thresholds gave CS-600
   class 4 = 78.6 %; the grid search on Andorra and a Catalunya re-run settled on
   `(0.25, 0.50, 0.66, 0.82)`, which meets every row.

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
