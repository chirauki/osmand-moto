# CLAUDE.md

Context for working on this repository. `README.md` is the user documentation; this file holds what a
session needs to know on top of it. This repository is public: no personal data, addresses or secrets here.

## What this is

An OsmAnd plugin (`.osf`) for motorcycles, aiming at Calimoto-like curvy routing and DMD2-like offroad
routing, offline:

- five routing profiles: `moto_fast`, `moto_touring`, `moto_curvy`, `offroad_facil`, `offroad_medio`;
- the DMD2 Topo map style;
- 27 downloadable maps with a precomputed curvature tag (`osmand_curvature`, 1-4) and road heights.

Status on 2026-12-23: v0.2.6 released, all maps published with heights, both confirmed on an iPhone.

## Working rules

- Talk to the owner in Spanish. Code, comments, commits and docs in English (some older comments and the
  profile names are Spanish; leave them).
- Local commits are fine. Ask first, naming action and target, before pushing, tagging, releasing, running
  the maps workflow, editing releases or `gh-pages`, or posting anywhere else.
- Use only free GitHub runners.
- The owner tests on an iPhone (iPhone 13 Pro Max, OsmAnd iOS 5.5.1). Check every plugin change against
  the OsmAnd-iOS source as well as Android's. Nothing has been tested on an Android phone.
- State what was tested on the phone, what only on the computer, and what was only read in source code.
- For OsmAnd's own repositories: PRs need an "AI disclaimer" section, comments are marked "(gen by AI)",
  with no session links or tool banners (see their `AGENTS.md`).

## Decisions to keep

- Keep the file name `routing/moto_curvy_offroad.xml`: installed profiles refer to it.
- Offroad fácil and medio must be able to use forest tracks. The three road profiles must not load tracks
  (memory, see below). A test covers both.
- `moto_curvy` gives no real bonus to curves on `unclassified` roads. The owner rejected "more curves":
  narrow roads ridden almost at a standstill are no fun. Extra weight on curves also made other routes
  far too long.
- Straight primaries are penalised more than straight secondaries; the reason and the reference routes
  against Calimoto are in `tools/route-compare/README.md`. Rerun those routes after any change to
  `moto_curvy`.
- The curvature thresholds have thin margins: rerun the table in `tools/curvature/CALIBRATION.md` if the
  scorer or the splitter changes.
- Map file names carry no month: old and new maps would both stay installed.

## How the routing works

- Segment cost = distance / min(maxSpeed, clamp(speed) * priority), plus penalties. In each block the
  first matching rule wins. A priority bonus is capped by `maxSpeed`, so twisty roads win mainly because
  straight ones are penalised.
- The profiles need A* ("Standard"). OsmAnd's default (HH) uses shortcuts precomputed for the car.
- OsmAnd deletes a routing file that it cannot parse, without telling. `build_osf.py` checks it.
- Our tag reaches the router through `<routing_type ... mode="amend"/>` in `rendering_types.xml`
  (`scripts/make_rendering_types.py`).
- A custom map cannot sit on top of the official one: same way ids, the first one loaded wins. Users must
  delete the official map of the region.

## OsmAnd for iOS: known traps

- **Memory**: loaded map tiles are limited to 10 % of the RAM. Beyond that it unloads and reloads them
  without end (progress bar stuck near 100 %) or fails with "The route is too long to calculate on this
  device". Hence no tracks in road profiles and `heuristicCoefficient` (curvy 3.5, touring 1.6, others 2).
  Known failure: Vilanova → Berga with `offroad_facil` and elevation on. Intermediate points solve it.
- **Installing over an older plugin** can lose the routing or style file. It is an OsmAnd bug
  (osmandapp/OsmAnd-iOS#6394, open): delete the plugin first, or replace only the XML.
- It ignores the plugin's `route_calculation_method`; users select A* by hand (README).
- Profiles need `derivedProfile: "default"`, or the app crashes on every start.
- Style file names must contain no `-` or `_`.
- **Plugin maps are never flagged as outdated**, on Android either. That is why the index has
  `firstsubname` (publication date) and `secondsubname` (size). The plugin's `mapping` must list each index
  field, so a new field needs a new plugin version. Installed maps are deleted in Maps & Resources ›
  Local, where they appear under the file name, not in "Curvature maps".
- Do not add an explicit download action to the map descriptions: it hides the normal button.
- The route menu turns `height_obstacles` on only together with a level of the group
  `relief_smoothness_factor`. That level must stay off by default; the slope rules look at
  `height_obstacles` alone.
- 5.5 has a new "shared" routing engine, off by default. The profiles are not tested with it.

## Maps

- `maps/regions.json` lists the regions. `.github/workflows/maps.yml` runs on the 3rd, 6th and 10th of each
  month and does nothing if the extract is already released; a manual run always builds. A full run takes
  about an hour. First scheduled run with the current code: January 3, 2027; check that it worked.
- `build_region.sh`: download the extract → tag curvature → heights → MapCreator → `validate_obf.py` → zip and
  metadata. `publish_maps.sh`: assets to release `maps-YYYY-MM` (month of the extract), then `maps.json` to
  `gh-pages`; keeps the two newest map releases.
- The metadata `timestamp` is the date of the OSM extract. It does not change when a map is rebuilt from the
  same extract; the date shown to users is the upload date of the asset.
- Publishing only the index: run `make_index.py` and commit the result to `gh-pages`. No rebuild needed.
- Memory decides everything: Catalunya fails with a 6g heap and works with 8g; the default is 10g. Portugal
  does not fit in a runner, so it is built in two parts and merged. Numbers in `docs/measurements.md`.
- When merging, never pass `--poi` to `merge-index`: it assigns POIs to the wrong towns. Pass `--address`.
- Heights: Copernicus GLO-30, converted by `scripts/elevation_tiles.py`. MapCreator wants uncompressed int16
  TIFFs, `N41E001.tif`, 3602x3602. A missing tile is open sea. It is a surface model, so heights are wrong
  next to tunnels and slightly high under trees; bridges and tunnels get none. The licence notice in the
  README and the release notes is mandatory.

## Commands

    python3 -m venv .venv && .venv/bin/pip install -r tools/curvature/requirements.txt
    .venv/bin/python -m pytest scripts/tests
    (cd tools/curvature && ../../.venv/bin/python -m pytest)
    python3 scripts/build_osf.py --version v0.0.0
    MC_HOME=/path/to/OsmAndMapCreator scripts/build_region.sh andorra_europe build/andorra

- `andorra_europe` and `spain_ceuta_europe` are the quick regions for an end-to-end test.
- `validate_obf.py` and `build_region.sh` need `MC_HOME`; the Java tools need JDK 17.
- After changing the routing file: run the tests, `tools/profile-check`, and `tools/route-compare` on the
  reference routes.
- The Java router does not show the iPhone's memory problem. To reproduce it, build the native router from
  `osmandapp/OsmAnd-core-legacy` (branch of the app version, stub Skia headers, its bundled protobuf) and
  run it with a 600 MB limit. That test program is not in this repository.
- `data/`, `build/`, `dist/` and `.venv/` are git-ignored.

## Releasing the plugin

1. Tests pass, `main` is pushed (with the owner's OK).
2. Push an annotated tag `vMAJOR.MINOR.PATCH`. `release.yml` builds the bundle and creates the release.
3. Check that `releases/latest/download/osmand-moto.osf` has the new version and the expected routing file.
4. If only the routing changed, users can import just `moto_curvy_offroad.xml`.

Map releases must never become "Latest": the download links depend on it.

## Not verified yet

- `moto_fast`, `moto_touring` and `offroad_medio` on the iPhone since v0.2.4 (fine on the computer).
- Anything on Android.
- The unattended monthly run.

Design history: `docs/superpowers/` (specs and plans, partly outdated; this file and the README win).
