# osmand-moto

OsmAnd plugin bundle for motorcycle riding:

- **Routing profiles** (`routing/moto_curvy_offroad.xml`):
  - Road: `moto_fast` (quickest, motorways welcome), `moto_touring` (avoids motorways and
    dual carriageways, national roads fine) and `moto_curvy` (Calimoto-like curvy roads).
  - Offroad: `offroad_facil` and `offroad_medio` (DMD2-like offroad easy/medium).
- **Map style** (`rendering/DMD2Topo.render.xml`): DMD2-like topo style, day and night.
- **Curvature maps**: OsmAnd maps with a precomputed road curvature tag that `moto_curvy`
  rewards, rebuilt every month and downloaded from inside OsmAnd. See
  [Curvature maps](#curvature-maps).

## Install

Download `osmand-moto.osf` from the
[latest release](https://github.com/chirauki/osmand-moto/releases/latest/download/osmand-moto.osf)
and open it with OsmAnd. It installs the "Moto routing (osmand-moto)" plugin with:

- five profiles derived from Motorcycle: Moto Fast, Moto Touring, Moto Curvy,
  Moto Offroad fácil and Moto Offroad medio;
- the routing config and the DMD2 Topo map style, already selected in every profile;
- on Android, the route calculation method set to Standard. On an iPhone you have to choose it
  yourself, see below.

Works on OsmAnd for Android and iOS (tested on OsmAnd iOS 5.4.8).

### Set the routing algorithm on an iPhone

OsmAnd's default algorithm (Highway Hierarchies) uses shortcuts precomputed for the car profile and
does not follow these profiles' priorities. OsmAnd for iOS ignores the setting that the plugin
brings, so change it once:

1. Enable the "OsmAnd development" plugin. The setting is hidden without it.
2. Open Settings › Moto Curvy › Navigation › Route parameters.
3. Under Development, set Routing algorithm to **A\***.

It applies to every profile, including the built-in ones, whose long routes then take longer.

### Update

On Android, open the new `osmand-moto.osf` the same way, without removing the old version.

On an iPhone, do not install the new version over the old one: OsmAnd can lose the routing file or
the map style (see below). Instead:

1. Switch to a profile that is not one of the Moto ones.
2. Delete the plugin in OsmAnd.
3. Open the new `osmand-moto.osf`.

If only the routing changed, it is enough to share the new
[`moto_curvy_offroad.xml`](https://github.com/chirauki/osmand-moto/releases/latest/download/moto_curvy_offroad.xml)
with OsmAnd and choose to replace the existing file. The plugin then keeps showing its old version.

### If the Moto profiles stop calculating routes after an update

This happens on iOS when the plugin is installed over an older version. OsmAnd imports the new files
and, at the same time, reactivates the plugin from its stored copy. Both tasks use the same temporary
folder and delete it when they finish, so one of the new files may be gone before it is copied, after
the old one was already removed. If the routing file is lost, no Moto profile calculates a route, the
built-in ones still do, and OsmAnd may show "Application mode '…' is not supported". If the map style
is lost, the map falls back to another style.

To repair it, delete the plugin and install it again. If only the routing file is missing, you can
instead share `moto_curvy_offroad.xml` (link above) with OsmAnd, keeping that exact name. If routes
still fail, close OsmAnd completely and open it again.

### Long routes

A* needs a lot of memory. OsmAnd for iOS keeps the loaded map within 10 % of the RAM; once that is
full it unloads and reloads map tiles over and over, and the progress bar stays near the end without
finishing. Routes of about 200 km work with Moto Curvy, but very long ones, such as Lisboa → Porto,
can still hang or fail with "The route is too long to calculate on this device". Add intermediate
points about 100 km apart in a straight line, for example Leiria and Coimbra on that route. OsmAnd
then calculates each stretch on its own.

To save memory, the road profiles (Fast, Touring and Curvy) do not use tracks: if the destination is
on one, the route ends at the nearest road. The two offroad profiles do use them.

### Slopes in the offroad profiles

The option "Use elevation data" ("Usar datos de elevación") of Moto Offroad fácil and medio avoids steep
roads and tracks. It is off by default and needs a map with heights. To turn it on:

- **iPhone**: in the route screen, open the settings ("Configuración"), then "Use elevation data", and
  choose "Less hilly" ("Poco empinado"). "Any" ("Cualquiera") turns it off. In v0.2.5 and earlier that menu
  only has "Any": use the switch in Settings › Moto Offroad fácil › Navigation › Route parameters instead,
  and do not press Done in the menu, because that turns it off again.
- **Android**: turn on "Use elevation data" in the route options. (Taken from OsmAnd's source code, not
  tested on a phone.)

The search visits up to twice as many roads or more, so long routes may not finish on an iPhone. On an
iPhone 13 Pro Max, Santa Coloma de Queralt → Vilanova i la Geltrú (70 km) works, but Vilanova → Berga with
Moto Offroad fácil fails with "The route is too long to calculate on this device". Add an intermediate
point about halfway, such as Igualada, or turn the option off.

Next to tunnels the heights are those of the hillside above, so a road with tunnels can look much steeper
than it is, and this option may avoid it.

## Curvature maps

`moto_curvy` works with any OsmAnd map, but only these maps tell it which roads are twisty. They
cover:

- Spain: every region, including the islands, Ceuta and Melilla;
- mainland Portugal, Madeira and the Azores, in one map;
- Andorra;
- France: Pyrénées-Atlantiques, Hautes-Pyrénées, Haute-Garonne, Ariège and Pyrénées-Orientales;
- Italy: Sardinia.

To install one:

1. In OsmAnd, open Maps & Resources and find "Curvature maps" ("Mapas con curvas" in Spanish) in
   the list of regions. Download the regions you need.
2. Delete the official OsmAnd map of the same regions, if you have it (iOS: Maps & Resources ›
   Local; Android: local maps). With both installed, OsmAnd may use the official one, which has
   no curvature data. Ours have names ending in `_moto`.
3. If OsmAnd Live updates are on for those regions, turn them off.

### Update the maps

New maps are built when OsmAnd publishes its monthly extracts, normally in the first days of the
month. OsmAnd does not tell you about them: it only checks for updates of its own maps. In plugin
versions after v0.2.4, "Curvature maps" shows the publication date of each map: if it is later than
the day you downloaded yours, there is a new one. If the list looks old, close OsmAnd completely and
open it again.

- **iPhone**: the list has no button to update a map you already have. Delete it in Maps & Resources ›
  Local, then download it again from "Curvature maps".
- **Android**: open the three-dot menu of the map in "Curvature maps" and choose Download. There is no
  need to delete the old one. (Taken from OsmAnd's source code, not tested on a phone.)

### Differences from the official maps

- Heights come from Copernicus GLO-30 (maps published since 2026-12-23; earlier ones have none). It
  measures the surface, trees and buildings included, so climbs and slopes tend to come out high.
- No data for OsmAnd's fast (HH) routing. The Moto profiles do not use it, but other profiles may
  take longer to calculate long routes.
- In Portugal, Madalena, Olival and Nogueira do Cravo appear with "(Europe)" after the name.

## Uninstall

Removing the plugin does not undo everything it installed:

- **Profiles** (Android and iOS): OsmAnd only disables them. They stay in
  Settings › Profiles and come back if you install the plugin again. Delete the five
  "Moto …" profiles there if you no longer want them.
- **Routing config and map style** (iOS only): OsmAnd iOS copies them straight into
  its `routing` and `rendering` folders, outside the plugin's own folder, so they stay
  after the plugin is removed. In the Files app, under OsmAnd Maps, delete
  `routing/moto_curvy_offroad.xml` and `rendering/DMD2Topo.render.xml`. Only delete the
  routing file if no other profile uses it. Android keeps both files in the plugin's
  folder and deletes them with the plugin.

Before removing the plugin, switch to a profile that is not one of its own.

## Build and release

    python3 scripts/build_osf.py --version v0.1.0   # writes dist/osmand-moto.osf

The bundle is defined in `plugin/plugin.json`. Every profile starts from
`plugin/base_prefs.json` (widgets, units, voice, layers), imported from a real OsmAnd
profile export with `scripts/import_base_profile.py Export.osf`. The build checks that both XML files parse
and that every profile points to an existing router (OsmAnd silently deletes a routing
file it cannot parse).

Pushing a tag `vMAJOR.MINOR.PATCH` runs `.github/workflows/release.yml`, which builds the
bundle and attaches it to a GitHub release twice: as `osmand-moto-<tag>.osf` and as
`osmand-moto.osf` (fixed name for the "latest" download link). The routing file is attached on
its own too, for the repair described above. OsmAnd ignores the file
name and identifies the plugin by its id, so installing either one replaces any earlier
version. The plugin version is derived from the tag.

### Maps

`.github/workflows/maps.yml` builds the maps of `maps/regions.json` every month and publishes them
in a `maps-YYYY-MM` release, plus the index that the plugin reads from GitHub Pages. To build one
on a Mac or Linux machine, with JDK 17 and an OsmAndMapCreator build:

    python3 -m venv .venv && .venv/bin/pip install -r tools/curvature/requirements.txt
    MC_HOME=/path/to/OsmAndMapCreator scripts/build_region.sh andorra_europe build/andorra

`scripts/publish_local.sh` does the same and publishes the result. Portugal is too big for one run:
it is cut in two along district borders and merged ("split" in `maps/regions.json`), with the same
command. Build times and memory are in `docs/measurements.md`.

Tests:

    .venv/bin/python -m pytest scripts/tests
    (cd tools/curvature && ../../.venv/bin/python -m pytest)

## Layout

| Path | Contents |
|------|----------|
| `routing/` | OsmAnd routing config (`routing.xml` format) |
| `rendering/` | OsmAnd rendering style |
| `plugin/` | Plugin metadata and profile definitions used to build the `.osf` |
| `maps/` | Regions with a curvature map |
| `scripts/` | Build and publish scripts for the plugin bundle and the maps |
| `tools/curvature/` | Tags the roads of an OSM extract with their curvature |
| `tools/` | Development tools: profile checker and route comparison (Java, OsmAnd router) |
| `docs/` | Design and build measurements |
| `.github/workflows/` | Plugin release and monthly maps |

## License

Map data © OpenStreetMap contributors, available under the Open Database License (ODbL).

Heights in the curvature maps: produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and
© Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA;
all rights reserved. The organisations in charge of the Copernicus programme by law or by delegation
do not incur any liability for any use of the Copernicus WorldDEM-30.
([Licence](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/license/License-COPDEM-30.pdf);
these terms also apply if you redistribute the maps.)
