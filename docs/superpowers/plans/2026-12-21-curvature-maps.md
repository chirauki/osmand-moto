# Curvature-tagged OsmAnd maps Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Monthly GitHub Actions pipeline that builds 27 OsmAnd OBF maps carrying an `osmand_curvature` routing tag, published through the plugin's download section, plus a `moto_curvy` profile retuned to use the tag.

**Architecture:** A Python/pyosmium tagger scores and splits road ways and writes the tag into the region's OsmAnd extract; OsmAndMapCreator `generate-obf` builds the OBF with a `rendering_types.xml` that keeps the tag in the routing section. One matrix job per region on free GitHub runners; a publish job creates a monthly release (not "latest"), writes `maps.json` to the `gh-pages` branch, and prunes old map releases. Regions too big for runners are built with the same script on the owner's Mac and uploaded to the same release.

**Tech Stack:** Python 3.12, pyosmium 4.4.0, pytest, JDK 17, OsmAndMapCreator (`https://download.osmand.net/latest-night-build/OsmAndMapCreator-main.zip`), bash, GitHub Actions, `gh` CLI.

**Spec:** `docs/superpowers/specs/2026-12-21-curvature-maps-design.md`

## Global Constraints

- Code, comments, commit messages, README and docs in English. Explanations to the owner in Spanish.
- Local commits per task are fine. Pushing, tags, releases, repo settings (Pages) and anything on the owner's phone need the owner's explicit OK.
- Commits use the repo's configured identity (GitHub noreply email); end messages with the session attribution lines.
- Tag name: `osmand_curvature`, values `1`–`4`; untagged means straight (class 0).
- Drivable classes tagged: `motorway`, `motorway_link`, `trunk`, `trunk_link`, `primary`, `primary_link`, `secondary`, `secondary_link`, `tertiary`, `tertiary_link`, `unclassified`, `residential`, `living_street`, `service`, `track`. Ways (or pieces) shorter than 100 m stay untagged.
- Source extracts: `https://builder.osmand.net/osm-extract/<id>/<id>.pbf`. Wiki env vars: `WIKIDATA_MAPPING_URL=https://builder.osmand.net/basemap/web-maps/wikidata_mapping.sqlitedb`, `WIKIRANKING_MAPPING_URL=https://builder.osmand.net/basemap/web-maps/wiki_ranking.sqlitedb`. No `--srtm` (elevation is phase 2, out of this plan).
- Map file names: our own, `<Id capitalised>_moto.obf` (e.g. `Spain_catalunya_europe_moto.obf`), zipped as `<name>.obf.zip`.
- Map releases are tagged `maps-YYYY-MM` and created with `--latest=false`; the bundle release `vX.Y.Z` must stay "Latest" (README links `releases/latest/download/osmand-moto.osf`).
- Keep `routing/moto_curvy_offroad.xml` as the routing file name; bundle profiles keep `derivedProfile: "default"`.
- No budget for paid runners.

## Review Focus

1. **Bundle "Latest" link hijacked:** a map release created without `--latest=false` becomes "Latest" and breaks the README download link. Test in Task 8 (workflow lint step greps the release command).
2. **Region missing this month** (failed job, or built later on the Mac): the index must still list that region, pointing at the previous month's asset, never drop it. Test in Task 7 (`test_index_falls_back_to_previous_release`).
3. **Way splitting breaks routing topology:** pieces must share their cut node, keep all tags, and route relations must list the pieces in order; ways in turn restrictions are never split. Tests in Task 3.
4. **Extract unchanged since the last build:** the scheduled run must skip instead of publishing an identical month. Test in Task 8 (`check_extract_changed` dry run).
5. **Index field names drift from what OsmAnd reads** (`filename`, `downloadurl`, `timestamp` in seconds, `containerSize`, `contentSize`, `name`, `type`): a typo makes the download section empty with no error. Test in Task 7 (`test_index_item_fields`) and on the device in Task 10.

---

## File Structure

```
tools/curvature/
  osmand_curvature/__init__.py
  osmand_curvature/score.py      geometry: resample, per-sample weights, density, classify
  osmand_curvature/split.py      where to cut a way into homogeneous stretches
  osmand_curvature/tagger.py     pyosmium pipeline: prepass, score+split, relations, merge
  osmand_curvature/__main__.py   CLI: python -m osmand_curvature SRC DST [--stats FILE]
  tests/test_score.py, tests/test_split.py, tests/test_tagger.py, tests/fixtures/*.osm
  requirements.txt               osmium==4.4.0, pytest
  CALIBRATION.md                 thresholds and the distributions that justified them
maps/regions.json                27 regions: id, names, runner, smoke route
scripts/make_rendering_types.py  rendering_types.xml from the MapCreator jar + our routing_type
scripts/build_region.sh          one region end to end (CI and the owner's Mac)
scripts/validate_obf.py          tag counts, size vs official, smoke route
scripts/make_index.py            maps.json from the map releases
scripts/publish_local.sh         fallback B: build on the Mac, upload to the month's release
scripts/tests/                   pytest for the scripts above and build_osf.py
.github/workflows/maps.yml       monthly pipeline
plugin/plugin.json, scripts/build_osf.py   download section
routing/moto_curvy_offroad.xml   moto_curvy retune
README.md                        maps section
```

---

### Task 1: Curvature scoring core

**Files:**
- Create: `tools/curvature/osmand_curvature/__init__.py`, `tools/curvature/osmand_curvature/score.py`, `tools/curvature/requirements.txt`
- Test: `tools/curvature/tests/test_score.py`

**Interfaces:**
- Produces:
  - `to_xy(coords: list[tuple[float, float]]) -> list[tuple[float, float]]` (lon/lat → local metres, equirectangular at the mean latitude)
  - `sample_weights(xy) -> tuple[list[float], list[float]]`: positions (cumulative metres) of 10 m resampled points and their curvature weight; radius from the points 3 samples (30 m) before and after; weight by radius `<30: 2.0, <60: 1.6, <100: 1.3, <175: 1.0, else 0`
  - `density(xy) -> tuple[float, float]`: (length_m, weighted curvy length / length)
  - `classify(d: float, thresholds=THRESHOLDS) -> int` with `THRESHOLDS = (0.10, 0.25, 0.45, 0.70)` (class 1..4 lower bounds; Task 4 recalibrates)

Port the spike algorithm (spec, "Spike results").

- [ ] **Step 1: Write the failing tests**: `test_straight_line_density_zero` (1 km straight → 0.0); `test_jittered_straight_stays_class_0` (1 km line with ±1 m alternating offsets every 10 m → `classify(...) == 0`); `test_arc_radius_20m_weight_2` (semicircle r=20 m: all interior weights == 2.0); `test_arc_radius_150m_weight_1`; `test_arc_radius_300m_weight_0`; `test_short_way_returns_zero_density` (50 m → density 0.0); `test_classify_bounds` (0.09→0, 0.10→1, 0.70→4).
- [ ] **Step 2: Run** `cd tools/curvature && python -m pytest tests/test_score.py -v` → FAIL (module missing).
- [ ] **Step 3: Implement `score.py`.**
- [ ] **Step 4: Run** the same command → PASS.
- [ ] **Step 5: Commit** `Add curvature scoring core`.

### Task 2: Segmentation into homogeneous stretches

**Files:**
- Create: `tools/curvature/osmand_curvature/split.py`
- Test: `tools/curvature/tests/test_split.py`

**Interfaces:**
- Consumes: `sample_weights`, `classify` (Task 1)
- Produces: `cut_indices(xy: list[tuple[float, float]]) -> list[int]`: node indices (exclusive of 0 and last) where the way is cut; empty list = keep whole.

Rule (spec leaves it to the builder; this is the decision): class per sample from the mean weight over a centred 200 m window; group samples into runs of equal class; repeatedly merge the shortest run under 300 m into its longer neighbour; then merge adjacent runs whose classes differ by less than 2; cut at the way node nearest each remaining run boundary; drop cuts that would leave a piece under 100 m or under 2 nodes.

- [ ] **Step 1: Write the failing tests**: `test_uniform_straight_no_cut`; `test_straight_then_hairpins_one_cut` (600 m straight + 600 m of r=25 m S-bends → exactly one cut, within 50 m of the transition); `test_short_bend_not_split` (2 km straight with one 150 m bend → no cut); `test_similar_classes_not_split` (two halves whose classes differ by 1 → no cut); `test_cut_is_existing_node_index` (all returned indices in `range(1, len(xy)-1)`).
- [ ] **Step 2: Run** `python -m pytest tests/test_split.py -v` → FAIL.
- [ ] **Step 3: Implement `split.py`.**
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `Split ways into stretches of homogeneous curvature`.

### Task 3: Tagger pipeline and CLI

**Files:**
- Create: `tools/curvature/osmand_curvature/tagger.py`, `tools/curvature/osmand_curvature/__main__.py`, `tools/curvature/tests/fixtures/small.osm`
- Test: `tools/curvature/tests/test_tagger.py`

**Interfaces:**
- Consumes: `to_xy`, `density`, `classify` (Task 1), `cut_indices` (Task 2)
- Produces: `tag_extract(src: Path, dst: Path, stats: Path | None = None) -> dict` and CLI `python -m osmand_curvature SRC DST [--stats FILE]`. Stats JSON: `{"roads": int, "split_ways": int, "new_ways": int, "km": {"<highway>": {"0": km, ..., "4": km}}, "seconds": {"prepass": s, "score": s, "merge": s}}`.

Pipeline: prepass reads relations only and collects ids of ways that are members of `type=restriction` relations (never split those). Pass 1 (`locations=True`, `flex_mem`) scores each drivable way, splits it per `cut_indices`, writes changed ways to an `.osc` (`version+1`); split pieces: first keeps the original id, the rest get ids from `max_way_id + 1` upward (written after the pass, when the max is known); every piece keeps all tags plus its own `osmand_curvature`. Relations of `type=route` that reference a split way are rewritten with the pieces in node order, same role. Pass 2: `osmium.MergeInputReader` + `osmium.io.Writer(dst, reader.header())`.

- [ ] **Step 1: Write the fixture `small.osm`** (hand-written OSM XML): way 10 straight 1 km `highway=tertiary`; way 20 = 600 m straight + 600 m hairpins `highway=secondary`; way 30 like way 20 but member of a `type=restriction` relation; a `type=route` relation listing way 20; way 40 `highway=footway` with hairpins.
- [ ] **Step 2: Write the failing tests**: `test_straight_way_untouched` (way 10 has no tag); `test_split_way_pieces` (way 20 → 2 ways, ids `20` and `> max id`, share the cut node, both keep `highway=secondary`, hairpin piece tagged ≥ 3, straight piece untagged); `test_route_relation_lists_pieces_in_order`; `test_restriction_member_not_split` (way 30 single way, tagged with its whole-way class); `test_non_drivable_ignored` (way 40 unchanged); `test_stats_json` (keys and `split_ways == 1`).
- [ ] **Step 3: Run** `python -m pytest tests/test_tagger.py -v` → FAIL.
- [ ] **Step 4: Implement `tagger.py` and `__main__.py`.**
- [ ] **Step 5: Run** the whole suite `python -m pytest -v` → PASS.
- [ ] **Step 6: Commit** `Add curvature tagger pipeline`.

### Task 4: Calibrate class thresholds

**Files:**
- Modify: `tools/curvature/osmand_curvature/score.py` (`THRESHOLDS`, and weights only if needed)
- Create: `tools/curvature/CALIBRATION.md`

Data: the OsmAnd extracts `andorra_europe` and `spain_catalunya_europe` (download to an ignored `data/` dir).

Acceptance (all must hold, record the numbers in `CALIBRATION.md`):
- Catalunya, `tertiary` + `unclassified` km: class 3+4 share between 10 % and 20 %; class 0 share ≥ 40 %.
- Andorra: CS-600 (Coll de la Gallina) ≥ 80 % of its km in class 4; CG-1 and the Envalira tunnel (CG-2a) ≥ 90 % class 0; CS-340 (Coll d'Ordino) mostly class ≥ 3.
- Catalunya: the C-15 and C-16 ≥ 90 % class 0.

- [ ] **Step 1:** Run the tagger with `--stats` on both extracts; add a small `--report-refs` option to the CLI (km per class per `ref`) if needed for the Andorra checks.
- [ ] **Step 2:** Adjust `THRESHOLDS` until the acceptance holds; update `test_classify_bounds` to the new values.
- [ ] **Step 3:** Run `python -m pytest -v` → PASS.
- [ ] **Step 4: Commit** `Calibrate curvature classes`.

### Task 5: Single-region build script with validation

**Files:**
- Create: `maps/regions.json`, `scripts/make_rendering_types.py`, `scripts/build_region.sh`, `scripts/validate_obf.py`, `scripts/tests/test_make_rendering_types.py`, `scripts/tests/test_regions.py`
- Modify: `.gitignore` (`data/`, `build/`)

**Interfaces:**
- Consumes: tagger CLI (Task 3); `tools/route-compare/RouteCompare.java` for the smoke route.
- Produces:
  - `maps/regions.json`: `[{"id": "spain_catalunya_europe", "name": {"": "Catalunya", "es": "Cataluña"}, "runner": "github", "smoke": [lat, lon, lat, lon]}, ...]`, exactly the 27 ids of the spec's Goal 1 (19 `spain_*`, `portugal_europe`, `andorra_europe`, the 5 `france_*` départements, `italy_sardegna_europe`); `smoke` = two towns ≥ 20 km apart inside the region.
  - `make_rendering_types.py <mapcreator_lib_dir> <out.xml>`: extracts `net/osmand/osm/rendering_types.xml` from `OsmAnd-java-*.jar`, inserts `<routing_type tag="osmand_curvature" mode="amend"/>` once inside `<category name="routing">`; exits non-zero if the category is missing.
  - `build_region.sh <region-id> <workdir>` → `<workdir>/out/<Name>_moto.obf.zip` and `<workdir>/out/<Name>_moto.json` (build metadata: `{"region": id, "extract_last_modified": "<HTTP date>", "timestamp": <same, epoch seconds>, "containerSize": int, "contentSize": int, "tag_counts": {"1": n, ..., "4": n}, "seconds": {...}, "peak_rss_mb": int}`). Env: `MC_HOME` (MapCreator dir), `JAVA_HEAP` (default `10g`).
  - `validate_obf.py <obf> <region-id>`: exit 1 unless the routing section has all of `osmand_curvature` 1–4 (via `inspector.sh -vrouting`), the size is within ±25 % of the official map's `contentSize` from `https://download.osmand.net/get_indexes?gzip=true`, and the smoke route succeeds with `moto_curvy`.

- [ ] **Step 1: Write failing tests**: `test_inserts_routing_type_once`, `test_fails_without_routing_category` (on a tiny XML fixture); `test_regions_file` (27 entries, unique ids, each has `name[""]`, `runner in {"github","local"}`, 4-number `smoke`).
- [ ] **Step 2: Run** `python -m pytest scripts/tests -v` → FAIL.
- [ ] **Step 3: Implement** the three scripts and `regions.json` (all `runner: "github"` for now).
- [ ] **Step 4: Run** tests → PASS; then `MC_HOME=... scripts/build_region.sh andorra_europe build/andorra` → zip and metadata produced, `validate_obf.py` exits 0.
- [ ] **Step 5: Commit** `Build and validate one curvature map per region`.

### Task 6: Local memory measurement

**Files:**
- Create: `docs/measurements.md`

- [ ] **Step 1:** On the Mac, run `build_region.sh spain_catalunya_europe` with `JAVA_HEAP=6g`, then `8g` (with the wiki env vars). Record time, peak RSS, peak disk, success, in `docs/measurements.md`.
- [ ] **Step 2:** Set the default `JAVA_HEAP` in `build_region.sh` to the smallest heap that succeeded plus 2 GB, capped at `12g`.
- [ ] **Step 3: Commit** `Record map build memory measurements`.

### Task 7: Download index and plugin download section

**Files:**
- Create: `scripts/make_index.py`, `scripts/tests/test_make_index.py`, `scripts/tests/test_build_osf.py`
- Modify: `plugin/plugin.json` (add `"downloads"`), `scripts/build_osf.py` (write `regionsJson` into the PLUGIN item)

**Interfaces:**
- Consumes: `maps/regions.json`; release assets `<Name>_moto.obf.zip` + `<Name>_moto.json` (Task 5).
- Produces:
  - `make_index.py --repo OWNER/REPO --out maps.json`: reads the two newest `maps-*` releases via `gh api`; for each region picks the newest release that has its asset. Output `{"generated": "<ISO8601>", "items": [{"filename": "<Name>_moto.obf.zip", "downloadurl": "<asset url>", "timestamp": <metadata timestamp>, "containerSize": <metadata containerSize>, "contentSize": <metadata contentSize>, "name": {"": ..., "es": ...}, "type": "map"}]}`. Core logic in `build_index(regions: list[dict], releases: list[dict]) -> dict` (pure, testable).
  - `plugin.json` `"downloads": {"name": {"": "Curvature maps", "es": "Mapas con curvas"}, "indexUrl": "https://chirauki.github.io/osmand-moto/maps.json"}`; `build_osf.py` emits on the PLUGIN item `"regionsJson": [{"scope-id": "osmand_moto", "path": "osmand_moto", "type": "map", "name": <downloads.name>, "items-url": {"url": <indexUrl>, "format": "json", "items-path": "items", "mapping": {"filename": "@filename", "downloadurl": "@downloadurl", "timestamp": "@timestamp", "containerSize": "@containerSize", "contentSize": "@contentSize", "name": "@name", "type": "@type"}}]`.

- [ ] **Step 1: Write failing tests**: `test_index_item_fields` (exact key set above, `timestamp` is int seconds); `test_index_falls_back_to_previous_release` (region missing in newest release → URL from the previous one); `test_region_missing_everywhere_is_omitted_and_reported`; `test_plugin_item_has_regions_json` (build_osf output: `regionsJson[0]["items-url"]["mapping"]` equals the mapping above).
- [ ] **Step 2: Run** `python -m pytest scripts/tests -v` → FAIL.
- [ ] **Step 3: Implement** `make_index.py` and the `build_osf.py` change.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `Add map download index and plugin download section`.

### Task 8: Monthly workflow and Mac fallback

**Files:**
- Create: `.github/workflows/maps.yml`, `scripts/publish_local.sh`, `scripts/check_extract_changed.py`
- Modify: `maps/regions.json` (`runner` per measurements), `docs/measurements.md`

**Interfaces:**
- Consumes: `build_region.sh`, `validate_obf.py` (Task 5), `make_index.py` (Task 7).
- Produces:
  - `check_extract_changed.py --repo OWNER/REPO`: prints `changed=true|false` and `month=YYYY-MM` for `$GITHUB_OUTPUT`, comparing the `Last-Modified` of `spain_catalunya_europe.pbf` with the `extract_last_modified` stored in the newest `maps-*` release's metadata asset.
  - `maps.yml`: `schedule: cron "0 4 3 * *"` plus `workflow_dispatch` with input `regions` (comma list, empty = all `runner: github`). Jobs: `check` → `matrix` (from `regions.json`) → `build` (per region: free disk by removing `/usr/share/dotnet`, `/usr/local/lib/android`, `/opt/ghc`, `/opt/hostedtoolcache/CodeQL`; JDK 17; Python 3.12; MapCreator download; cache the two wiki sqlitedb files; `build_region.sh`; `validate_obf.py`; upload artifact; `fail-fast: false`) → `publish` (create or reuse `maps-YYYY-MM` with `gh release create ... --latest=false`, upload assets, `make_index.py`, commit `maps.json` to `gh-pages` (this push also keeps the scheduled workflow from being auto-disabled), delete `maps-*` releases older than the two newest). `permissions: contents: write`.
  - `publish_local.sh <region-id>`: runs `build_region.sh` on the Mac, uploads to the current month's release with `gh release upload --clobber`, reruns `make_index.py` and pushes `gh-pages`.

- [ ] **Step 1:** `check_extract_changed.py` with a pure function `is_changed(last_modified: str, previous: str | None) -> bool`; test `test_unchanged_extract_skips` and `test_no_previous_release_builds` → FAIL, implement, PASS.
- [ ] **Step 2:** Write `maps.yml` and `publish_local.sh`. Add a test `test_map_release_not_latest` that asserts every `gh release create` in `maps.yml` and `publish_local.sh` carries `--latest=false`.
- [ ] **Step 3: Owner hand-off:** ask the owner to OK pushing, then to enable GitHub Pages from the `gh-pages` branch (or OK doing it via `gh api`).
- [ ] **Step 4:** Run `workflow_dispatch` with `regions=andorra_europe` → release `maps-YYYY-MM` exists, not "Latest", `https://chirauki.github.io/osmand-moto/maps.json` lists Andorra.
- [ ] **Step 5:** Run with `regions=spain_catalunya_europe,spain_andalusia_europe,spain_castilla-leon_europe,portugal_europe`; record time, RSS, disk per job in `docs/measurements.md`; set `runner: "local"` for any region that failed or ran over 5 h; build those with `publish_local.sh`.
- [ ] **Step 6:** Full `workflow_dispatch` (all `github` regions) → all 27 regions in `maps.json`.
- [ ] **Step 7: Commit** `Add monthly curvature map workflow`.

### Task 9: Retune moto_curvy

**Files:**
- Modify: `routing/moto_curvy_offroad.xml` (`moto_curvy` priority block), `tools/route-compare/README.md` (reference table)

Starting point: the spike's `c2` numbers (spec): untagged roads ~35 km/h effective (trunk 0.35, primary 0.55, secondary 0.6, tertiary 0.8, unclassified 1.0); curvy classes ramp to the 80 km/h cap. Keep unpaved/smoothness/urban/motorway penalties and every non-curvy profile untouched.

- [ ] **Step 1: Owner hand-off:** ask the owner for a second Calimoto Winding route (start, end, km, time; GPX if possible).
- [ ] **Step 2:** Run `RouteCompare` on Vilanova → Berga and the owner's route with the new Catalunya (or relevant) map; iterate the numbers. Target: within 15 % of Calimoto Winding's km on both, curviness above the current 281 °/km, and no more than 15 % of the route on untagged `unclassified` roads.
- [ ] **Step 3:** Run `tools/profile-check` and `python3 -I scripts/build_osf.py` → no errors.
- [ ] **Step 4:** Update the reference table in `tools/route-compare/README.md`.
- [ ] **Step 5: Commit** `Retune moto_curvy for curvature-tagged maps`.

### Task 10: README and device checks

**Files:**
- Modify: `README.md`

- [ ] **Step 1:** Add a "Curvature maps" section: covered regions; install from the plugin's download section; delete the official map of each covered region (iOS: Maps & Resources; Android: Local maps); turn off OsmAnd Live for them if on; how to check only our `_moto` file is listed for the region; monthly update; what is missing versus the official map (HH routing, elevation for now) and that the offroad slope options need elevation.
- [ ] **Step 2: Owner hand-off (iPhone):** with a bundle built from this branch, the owner checks: the download section lists the maps; one installs and shows as a separate file; after deleting the official map, `Moto Curvy` routes on it; whether a new `maps.json` is picked up without reinstalling the plugin (if it is only read once, note the workaround in the README).
- [ ] **Step 3:** Fix whatever the device check finds; commit `Document curvature maps`.
- [ ] **Step 4:** With the owner's OK, tag the next bundle version (`v0.2.0`).
