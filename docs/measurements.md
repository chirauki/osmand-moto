# Map build measurements

Measured on 2026-12-21/22. Catalunya local builds: Mac, `build_region.sh spain_catalunya_europe` with the wiki
databases, `JAVA_HEAP` set explicitly. CI builds: GitHub-hosted `ubuntu-latest` runners, default heap (10g).
The CI table is generated from the build metadata JSON of each map (`seconds`, `peak_rss_mb`, `containerSize`,
`contentSize`) and from the job start/end times of the three workflow runs.

## Local heap (Catalunya)

| Heap | Result | Generate | Tag | Peak RSS | Gen dir peak | Workdir peak | OBF | Zip |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 6g | OutOfMemoryError 998 s into generate | n/a | n/a | 6931 MB | 8624 MB | 9225 MB | n/a | n/a |
| 8g | OK, validation OK | 2823 s | 126 s | 8915 MB | 11730 MB | 12330 MB | 640147644 B | 349264531 B |

Each row is a single run. 6g fails and 8g works, so the default is the smallest working heap plus 2 GB: `JAVA_HEAP` defaults to 10g
(the cap in the plan is 12g). A region can override it with `"java_heap"` in `maps/regions.json`; an explicit
`JAVA_HEAP` environment variable wins over both.

## CI (default heap 10g)

"Job" is the whole build job (checkout, setup, MapCreator download, build, upload), in minutes.
"Generate" is the MapCreator step only. Peak RSS is the largest of the download, tag and generate steps.
Portugal, generated whole, produced no metadata in CI; its row is the failed job.

| Region | Job (min) | Generate (s) | Peak RSS (MB) | Zip (MB) | OBF (MB) | Runner |
|---|---:|---:|---:|---:|---:|---|
| spain_catalunya_europe | 43 | 2234 | 10912 | 349 | 640 | GitHub (run 50913631832) |
| spain_andalusia_europe | 31 | 1547 | 10884 | 281 | 508 | GitHub (run 50913631832) |
| spain_castilla-leon_europe | 27 | 1263 | 10877 | 273 | 480 | GitHub (run 50913631832) |
| spain_galicia_europe | 22 | 1060 | 10553 | 173 | 306 | GitHub (run 50967729671) |
| spain_valencia_europe | 22 | 1109 | 10767 | 189 | 349 | GitHub (run 50967729671) |
| spain_castilla-la-mancha_europe | 17 | 773 | 10207 | 151 | 256 | GitHub (run 50967729671) |
| spain_madrid_europe | 15 | 681 | 9297 | 115 | 220 | GitHub (run 50967729671) |
| italy_sardegna_europe | 13 | 616 | 9393 | 115 | 207 | GitHub (run 50967729671) |
| france_occitania_haute-garonne_europe | 12 | 577 | 8424 | 100 | 176 | GitHub (run 50967729671) |
| spain_aragon_europe | 12 | 467 | 10781 | 142 | 259 | GitHub (run 50967729671) |
| spain_basque-country_europe | 11 | 428 | 8089 | 97 | 169 | GitHub (run 50967729671) |
| spain_canarias_europe | 9 | 335 | 7213 | 77 | 138 | GitHub (run 50967729671) |
| france_new-aquitaine_pyrenees-atlantiques_europe | 8 | 330 | 8641 | 79 | 140 | GitHub (run 50967729671) |
| spain_extremadura_europe | 8 | 326 | 5216 | 62 | 126 | GitHub (run 50967729671) |
| spain_asturias_europe | 8 | 330 | 7961 | 54 | 94 | GitHub (run 50967729671) |
| spain_navarra_europe | 8 | 299 | 6099 | 63 | 114 | GitHub (run 50967729671) |
| france_occitania_pyrenees-orientales_europe | 7 | 211 | 5416 | 50 | 89 | GitHub (run 50967729671) |
| spain_murcia_europe | 7 | 247 | 5549 | 50 | 89 | GitHub (run 50967729671) |
| spain_baleares_europe | 6 | 252 | 6110 | 58 | 105 | GitHub (run 50967729671) |
| france_occitania_hautes-pyrenees_europe | 6 | 176 | 5080 | 47 | 76 | GitHub (run 50967729671) |
| spain_cantabria_europe | 6 | 167 | 5012 | 41 | 70 | GitHub (run 50967729671) |
| spain_melilla_europe | 4 | 16 | 1170 | 1 | 2 | GitHub (run 50967729671) |
| spain_ceuta_europe | 4 | 13 | 827 | 1 | 2 | GitHub (run 50967729671) |
| spain_rioja_europe | 4 | 69 | 3221 | 20 | 34 | GitHub (run 50967729671) |
| france_occitania_ariege_europe | 4 | 88 | 3934 | 29 | 47 | GitHub (run 50967729671) |
| andorra_europe | 3 | 37 | 1229 | 5 | 9 | GitHub (run 50912117849) |
| portugal_europe | 332 (failure, step limit) | n/a | n/a | n/a | n/a | GitHub (run 50913631832) |
| portugal_europe (local, 16g, whole) | n/a | 4915 | 15473 | 601 | 1163 | Mac |

Catalunya took 2234 s to generate in CI at 10g and 2823 s locally at 8g.

## Runner disk

After the workflow frees space (removing `/usr/share/dotnet`, `/usr/local/lib/android`, `/opt/ghc`,
`/opt/hostedtoolcache/CodeQL`) the runner had 105 GB free. The lowest free space sampled during the Portugal
build was 90.7 GB, so disk is not the constraint. Local Catalunya needed 12330 MB of working directory at 8g.

## Portugal

- CI at 10g heap: the job failed after 5 h 31 min, at the step limit of 330 min. Progress of the generate step:
  28% at 14 min, 50% at 47 min, 54% at 2 h 49 min, 57.9% at the limit. No OutOfMemoryError was logged.
- Local on the Mac (i9-9980HK, 8 cores / 16 threads, 32 GB) at 16g heap: generate 4915 s (82 min), tag 231 s, peak RSS 16224157696 B
  (15473 MB), OBF 1162787426 B, 8.9% smaller than the official OsmAnd Portugal map, curvature tags present.
- The slowdown at 10g is probably heap pressure (garbage collection near the heap limit), but this was not
  proven. Heap and machine both changed between the two runs, and the Mac is not simply faster: on Catalunya it
  was slower than CI (generate 2823 s at 8g vs 2234 s in CI at 10g). No run at 16g was done on a GitHub runner.
- First decision, now replaced: build it on the Mac at 16g. Since then it is built in two parts (next section).
- The local validation failed only on the smoke route: Lisboa-Porto, over 270 km apart, exceeded the router's
  2048 MB limit with `moto_curvy`. The map itself was fine. The smoke pair is now Lisboa-Santarem
  (38.7223, -9.1393 to 39.2362, -8.6859): 82.1 km, routed in 4 s. With the split, it became Coimbra-Aveiro,
  which crosses the cut.

## Portugal in two parts

`"split"` in `maps/regions.json` cuts the extract along district borders into north and south
(`scripts/split_extract.py`). Each part is generated on its own at the default 10g heap, and
`merge-index --address` joins them. Measured on the Mac on 2026-12-22 with
`build_region.sh portugal_europe`, both parts running at the same time (96 min in all, tagging, validation and
packaging included):

| Step | Time (s) | Peak RSS (MB) | OBF (MB) |
|---|---:|---:|---:|
| Tag | 340 | 2335 | n/a |
| Cut | 145 | 4545 | n/a |
| Generate north | 4215 | 9703 | 460 |
| Generate south | 5148 | 10767 | 701 |
| Merge | 75 | 3386 | 1165 |

Compared with the map generated whole at 16g:

- Roads: same set. 18 routes (6 pairs, 4 of them across the cut, with 3 profiles): identical GPX.
- Addresses: 112 of 425,775 streets missing and 122 extra, mostly in towns near the cut. Three towns whose name exists in both parts (Madalena, Olival, Nogueira do Cravo) get the suffix " (Europe)".
- POIs: 736 of 1,153,712 ids missing; the ones looked at (in an earlier run) were points of walking and cycling routes. 580 POIs
  list other towns.
- `merge-index --poi` must not be used: it assigned the wrong towns to about 700,000 POIs. With neither
  `--poi` nor `--address`, merge-index rebuilds both.
- Not tested yet: the app with two POI sections in one file.

In CI (run 51101207475, 2026-12-22) the whole workflow took 53 min and the map passed validation:

| Job | Job (min) | Generate or merge (s) | Peak RSS (MB) |
|---|---:|---:|---:|
| north | 26 | 1134 | 10925 |
| south | 48 | 2322 | 10958 |
| merge and validate | 2 | 42 | 3657 |

## Elevation

Measured on 2026-12-22/23 on the Mac, Catalunya at 8g, Copernicus GLO-30 heights (`scripts/elevation_tiles.py`).

| | Without | With |
|---|---:|---:|
| Generate (s) | 2823 | 4487 |
| Peak RSS (MB) | 8915 | 8976 |
| OBF (MB) | 640 | 696 |
| Zip (MB) | 349 | 385 |

The Mac also ran other tests during part of the second build. Preparing the tiles takes about a minute more and
40 MB of download per 1x1 degree cell. In CI (run 51285630315, 2026-12-23) the 27 maps took
54 min, Andalucía and Portugal included, with a peak RSS of at most 10,975 MB.

Error against the `ele` of 578 mountain passes in OSM: Copernicus median 1.7 m, 90 % below 6 m; the
`elevation-tiles-prod` skadi tiles 3.5 m and 10 m. Read through MapCreator's own class: 2.0 m and 6 m.

Merging a map of Andorra and one of Ceuta kept the heights of all 13,667 roads that have them.

OsmAnd's native router with the iPhone's memory limit (600 MB), "Usar datos de elevación" off and on:

| Route | Profile | km | climb (m) | km above 15 % | time (s) |
|---|---|---|---|---|---|
| Santa Coloma de Queralt-Vilanova | Fácil | 65 / 68 | 1355 / 1020 | 2.5 / 0.4 | 5 / 12 |
| 42.33,1.36-Berga | Fácil | 97 / 87 | 3260 / 1646 | 7.4 / 2.1 | 9 / 35 |
| 42.33,1.36-Berga | Medio | 107 / 101 | 4330 / 3468 | 12.0 / 7.0 | 7 / 21 |
| Vilanova-Berga | Fácil | 138 / 133 | 3696 / 2925 | 3.5 / 1.0 | 30 / 65 |

The last one fills the memory with the option on, and may not finish on the iPhone.

## Validation

27 of 27 maps passed validation: 26 were built in CI and Portugal on the Mac.

## Sources of figures not kept in the repo

- Runner free disk (105 GB): CI job log of run 50912117849.
- Portugal minimum free disk (90.7 GB), progress percentages and the absence of an OutOfMemoryError: the
  `log-portugal_europe` artifact of run 50913631832.
- "Routed in 4 s" for Lisboa-Santarem: a manual RouteCompare run on the Mac.
