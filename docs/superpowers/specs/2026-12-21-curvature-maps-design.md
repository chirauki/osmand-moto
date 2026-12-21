# Curvature-tagged OsmAnd maps: design

Date: 2026-12-21. Status: approved by the owner on 2026-12-21.

## Intent

The `moto_curvy` routing profile should prefer genuinely twisty roads, the way Calimoto's
"Winding" mode does, offline in OsmAnd. Today it can only reward road classes (tertiary over
secondary), because OsmAnd's maps carry no curvature information. In the reference test
(Vilanova i la Geltrú → Berga) it produces 156 km at 281 °/km where Calimoto Winding produces
207 km through the twisty hills west of Igualada.

The fix is to ship our own OsmAnd maps (OBF) that carry a precomputed curvature tag on every
road, and to make `moto_curvy` reward it. The maps **replace** the official OsmAnd maps of the
covered regions on the phone: OsmAnd cannot overlay extra data on official roads (two files
with the same way ids: only one is used, and the app does not let us choose which).

Users: the repo owner and a few close people, on iPhone (OsmAnd iOS) and possibly Android. The
owner sits with them to install; written instructions in the README are enough.

## Goals

1. A monthly, unattended GitHub Actions pipeline that builds curvature-tagged OBF maps for:
   - Spain: all 19 OsmAnd regions (17 communities, Ceuta, Melilla, incl. Baleares and Canarias)
   - Portugal (one OsmAnd region)
   - Andorra
   - France: Pyrénées-Atlantiques, Hautes-Pyrénées, Haute-Garonne, Ariège, Pyrénées-Orientales
   - Italy: Sardegna

   27 maps, about 6.6 GB uncompressed, 3.7 GB zipped (sizes of the official equivalents).
2. Content parity with the official map of each region, except for the added curvature tag:
   same source extract and boundaries, same file layout (map, routing, POI, address, transport)
   and Wikipedia/Wikidata enrichment of POIs. Road elevation data (`osmand_ele_*` tags, used
   only by the offroad profiles' slope options) is a **second phase**: the first release ships
   without it and the README says so.
3. Distribution through the plugin's own download section in OsmAnd: the plugin points at an
   index published on GitHub Pages; the maps themselves live in GitHub Releases. New monthly
   maps appear in OsmAnd without reinstalling the plugin.
4. `moto_curvy` retuned to use the tag, calibrated against Calimoto Winding on the reference
   route and on at least one more route.
5. README instructions to install the maps, remove the official ones, and update monthly.

## Non-goals

- A deadline-driven partial delivery. There is no date for the Sardinia trip yet; build the
  full pipeline in the normal order.
- Daily or hourly freshness. Monthly is enough; the owner does not use OsmAnd Live.
- Regions outside the list above, or on-demand regions for other users.
- HH routing sections (OsmAnd's precomputed shortcuts for car routing). Without them, car and
  plain Motorcycle profiles still route correctly in the covered regions, only slower to
  calculate on the phone. Possible later phase.
- Changing `moto_fast`, `moto_touring` or the offroad profiles' logic.

## Anti-goals (would make this a failure even if it technically works)

- Maps that silently lose something the official map has (missing POIs, addresses, or
  elevation) without the README saying so.
- A setup where the curvature quietly stops working on a phone (for example the official map
  winning over ours) with no way for the user to notice.
- Burning the owner's time every month: the pipeline must run without manual steps.

## Constraints and facts (verified)

- Router mechanics: segment cost = distance / min(maxSpeed, clamp(speed) * priority). Priority
  is the first matching `<select>` in `<way attribute="priority">`, so curvature must be
  expressed as `<if t="osmand_curvature" v="N">` blocks per road class.
- A custom tag reaches the routing section of the OBF by adding
  `<routing_type tag="osmand_curvature" mode="amend"/>` to the `routing` category of
  `rendering_types.xml` and passing it to OsmAndMapCreator with `--rendering-types=`.
  The Java and the C++ (iOS) routers both read such tags. Verified end to end in the spike.
- Official OBFs are built by OsmAndMapCreator `generate-obf` from per-region extracts that
  OsmAnd publishes at `https://builder.osmand.net/osm-extract/<region>/<region>.pbf`
  (for example `spain_catalunya_europe`, 305 MB, dated the 1st of each month). Official runs
  also pass `--max-height-tiles-in-ram=100`, `--srtm=<dir>` and the env vars
  `WIKIDATA_MAPPING_URL` / `WIKIRANKING_MAPPING_URL` pointing at
  `https://builder.osmand.net/basemap/web-maps/wikidata_mapping.sqlitedb` (2.1 GB) and
  `.../wiki_ranking.sqlitedb` (1.0 GB). See `OsmAnd-tools/obf-generation/indexes-batch-generate-*.xml`.
- OsmAnd's SRTM directory used for official builds is not published at a known URL. A public
  DEM source compatible with MapCreator's `--srtm` must be found (open item).
- Plugin download sections: a region object in the plugin JSON (`regionsJson`) with
  `scope-id`, `path`, `type`, `name`, and either static `items` or `items-url`
  (`url`, `format: "json"`, `items-path`, `mapping`) for an index fetched at runtime.
  Item fields: `filename`, `downloadurl`, `timestamp` (seconds), `containerSize`,
  `contentSize`, `name`, `type`. Supported on both Android (`CustomRegion.java`) and iOS
  (`OACustomRegion.mm`).
- OsmAnd iOS installs plugin routing/rendering files outside the plugin folder and does not
  remove them on uninstall; profiles are only disabled. Already documented in the README.
- Bundle profiles must set `derivedProfile: "default"` (iOS crash otherwise). Already in
  `scripts/build_osf.py`.
- GitHub-hosted runners (public repo, free): 4 vCPU, 16 GB RAM, ~14 GB free disk by default,
  6 h per job. Releases: 2 GiB per file.

## Spike results (2026-12-21, on the owner's Mac, throwaway code in a scratch dir)

- Curvature scorer: Python + pyosmium. Pass 1 reads the extract with node locations, scores
  each road way and writes changed ways to an `.osc`; pass 2 merges it into the extract with
  libosmium (`MergeInputReader`), so nodes are not copied through Python.
- Score: resample the way every 10 m; at each sample, circumradius through the samples 30 m
  before and after (ignores vertex jitter); weight the 10 m by radius (<30 m: 2.0, <60: 1.6,
  <100: 1.3, <175: 1.0, else 0); density = weighted curvy length / way length; classes
  1–4 at density ≥ 0.10 / 0.25 / 0.45 / 0.70; ways under 100 m untagged.
- Andorra: ranking by road matches local knowledge (Coll de la Gallina, Coll d'Ordino top;
  CG-1 valley road and the Envalira tunnel near 0). A control profile that forbids class 4
  fails to leave Ordino, proving the router reads the tag.
- Catalunya (Geofabrik extract, 276 MB): curvature 74 s, 2 GB RAM. MapCreator 48 min on
  16 cores, 13.6 GB RSS with `-Xmx12g` (no `--ram-process`), 12 GB peak disk, OBF 631 MB
  (346 MB zipped; the official one is 722 MB because it also has elevation and wiki data).
- Vilanova → Berga, all on the new map:

  | Profile | km | time | °/km |
  |---|---|---|---|
  | moto_fast | 121 | 1:22 | 78 |
  | moto_curvy (current) | 156 | 2:50 | 281 |
  | curvy_c: bonus for curvy classes only | 147 | 2:37 | 277 |
  | curvy_c2: also straight roads cut to ~35 km/h | 164 | 3:22 | 349 |
  | Calimoto Winding | 207 | 3:09 | — |

  Lesson: because the effective speed is capped at `maxSpeed` (80), bonuses alone give at most
  ~1.5× preference; penalising straight roads is what moves the route. `c2` also pulled in
  34 km of unnamed `unclassified` roads, which need checking (narrow or unpaved but untagged).
- Class thresholds are too generous: in Catalunya 37 % of tertiary/unclassified km land in
  classes 3–4.

## Approaches considered (for where the monthly build runs)

- **A. Everything on free GitHub-hosted runners** (chosen). One monthly workflow, one matrix
  job per region, no dependency on the owner's Mac. Disk is solved by deleting preinstalled
  toolchains at job start (common practice, frees ~40–50 GB). Memory must be verified: the
  spike's 13.6 GB is mostly the heap we allowed, not what MapCreator needs.
- **B. The owner's Mac as a self-hosted runner.** Fits everything (16 cores, 32 GB) but needs
  the Mac on ~8 h a month, and a self-hosted runner on a public repo must be locked down so
  forks cannot run code on it. Kept only as the fallback for regions that do not fit A.
- **C. Manual script on the Mac.** Simplest, but needs the owner to remember every month.
  Rejected (anti-goal).

Chosen by the owner: **A, with B only for regions that do not fit** (most likely candidate:
Portugal, the largest at ~1.3 GB OBF, about twice Catalunya). There is no budget for paid
runners. Regions that do not fit (RAM, disk, or the 6 h job limit on 4 vCPU) are built on the
owner's Mac when convenient, not on the scheduled date: they are excluded from the scheduled
matrix and built by a manually started workflow on a self-hosted runner (or a documented local
script that uploads to the same release; builder's choice). Which regions need it is decided
from measurements, not upfront. The monthly release and index must tolerate those maps arriving
later than the rest.

## Design

### Pipeline (per region, one matrix job)

1. Free disk (remove preinstalled SDKs), set up JDK 17 and Python.
2. Download OsmAndMapCreator (pinned version) and the region extract from
   `builder.osmand.net/osm-extract/<region>/<region>.pbf`.
3. Restore from the Actions cache: the two wiki sqlitedb files (3.1 GB of the 10 GB cache
   limit); download them on a cache miss.
4. Run the curvature tagger (productionised spike code, in `tools/curvature/` of this repo,
   with tests) → tagged `.osm.pbf`.
5. Run `generate-obf` with our `rendering_types.xml` (the bundled one plus the
   `osmand_curvature` routing type, generated at build time from the MapCreator jar so it
   never drifts), the wiki env vars, and a heap size chosen from the memory measurement.
   Phase 2 adds `--srtm=` and `--max-height-tiles-in-ram=100`.
6. Validate the result (see Validation), zip it, upload it as a job artifact.

A final job gathers the artifacts, creates the monthly release, uploads the zipped maps,
regenerates the download index and publishes it to GitHub Pages, then deletes the previous
month's map release so the repo holds one month of maps.

Trigger: scheduled on a day after OsmAnd publishes new extracts (they are dated the 1st; the
job should check the extract's `Last-Modified` and skip if nothing changed since the last
release), plus manual `workflow_dispatch` with an optional region filter for reruns.

The region list lives in one file in the repo (OsmAnd region id, display names), read by
both the workflow matrix and the index generator.

### Curvature tagging

Start from the spike algorithm, with these changes:

- **Split long ways** into stretches of homogeneous curvature, so a way that is half straight
  and half hairpins gets two tags instead of an average. Split only at existing nodes, keep
  the original way id on the first piece and allocate new ids above the extract's maximum for
  the rest, copy all tags, and repair relations (routes, turn restrictions) that reference the
  split way. The builder decides the segmentation rule (for example a minimum stretch of
  ~300 m and a class change of at least 2).
- **Recalibrate classes** so that classes 3–4 mean "mountain-pass twisty", not "any bend".
  Use Andorra and Catalunya distributions and the Calimoto comparison.
- Tag only drivable classes from `motorway` to `track`; ways under 100 m untagged.

### Routing profile

Rewrite the `moto_curvy` priority block:

- Straight (untagged) roads of every class get a low effective speed (~35 km/h, as in the
  spike's `c2`), so detours onto curvy roads pay off.
- Curvy classes ramp the effective speed up to the 80 km/h cap.
- Keep the current penalties for unpaved, bad smoothness, urban streets and motorways.
- Decide how much to trust `unclassified` roads (the spike's `c2` route used 34 km of them).

Calibrate with `tools/route-compare` on Vilanova → Berga plus at least one more Calimoto
reference route that the owner records. The bundle keeps working on official maps (no tag
= straight), which is acceptable: it then behaves like a slightly stricter current profile.

### Distribution

- Maps: one GitHub Release per month (`maps-YYYY-MM`), zipped. **File names are our own**,
  derived from the official ones: `Spain_catalunya_europe_moto.obf` (exact suffix: builder's
  choice). OsmAnd will never overwrite them with an official update; the cost is that the user
  must delete the official map, which the README covers and the owner does in person with the
  other users. To be confirmed on the owner's iPhone that OsmAnd lists them as separate maps.
- Index: `maps.json` on GitHub Pages, one entry per map with `filename`, `downloadurl`,
  `timestamp`, `containerSize`, `contentSize`, `name`, `type: "map"`.
- Plugin: `plugin/plugin.json` gains a download region with `items-url` pointing at the Pages
  index; `scripts/build_osf.py` writes it into the PLUGIN item (`regionsJson`).

### README

New section: install the maps from the plugin's download section, delete the official map of
each covered region (iOS: Maps & Resources; Android: Local maps), disable OsmAnd Live for those
regions if it is on, how to check that the curvature map is the one in use (only our file is
listed for the region in the local maps screen), how to update each month, and what is lost
versus the official map (HH routing, and elevation until phase 2).

### Validation (per build)

- The OBF opens and its routing section contains `osmand_curvature` values 1–4
  (BinaryInspector).
- Size within a sane range of the official map of the same month (flags lost content).
- A smoke route per region with `tools/route-compare` succeeds.

## Decisions from the builder check

1. Map file name: our own name (see Distribution). Owner tests on the iPhone that the maps
   install from the plugin's download section and show as separate maps.
2. Oversized regions: no budget; fallback B on the owner's Mac, off-schedule, for the regions
   that measurements show do not fit.
3. Elevation: second phase. Finding a DEM source compatible with MapCreator `--srtm` is not on
   the critical path.
4. Owner's manual steps: the owner records a second Calimoto Winding reference route and does the
   on-device checks (installation from the plugin, update behaviour, routes on iOS) when asked.
   The plan must include these as explicit hand-off points.
5. No deadline (the Sardinia trip has no date yet).

## Open items

1. **Memory and time per region** on runners: measure Catalunya with a lower heap first; that
   decides the heap setting and which regions need fallback B.
2. **DEM source** for phase 2.

## Left to the builder

- Exact class thresholds, split rule and profile numbers (calibrated as described).
- Workflow structure, caching keys, retry policy.
- Test strategy for the curvature tagger (unit tests on synthetic geometries: straight line,
  constant-radius arcs, hairpins, jittered straight line).
