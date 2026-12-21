# osmand-moto

OsmAnd plugin bundle for motorcycle riding:

- **Routing profiles** (`routing/moto_curvy_offroad.xml`):
  - Road: `moto_fast` (quickest, motorways welcome), `moto_touring` (avoids motorways and
    dual carriageways, national roads fine) and `moto_curvy` (Calimoto-like curvy roads).
  - Offroad: `offroad_facil` and `offroad_medio` (DMD2-like offroad easy/medium).
- **Map style** (`rendering/DMD2Topo.render.xml`): DMD2-like topo style, day and night.
- **Custom maps** (planned): OBF maps with a precomputed road curvature tag that the
  `moto_curvy` profile can reward. Distributed through the plugin's own download section.

## Install

Download `osmand-moto.osf` from the
[latest release](https://github.com/chirauki/osmand-moto/releases/latest/download/osmand-moto.osf)
and open it with OsmAnd. It installs the "Moto routing (osmand-moto)" plugin with:

- five profiles derived from Motorcycle: Moto Fast, Moto Touring, Moto Curvy,
  Moto Offroad fácil and Moto Offroad medio;
- the routing config and the DMD2 Topo map style, already selected in every profile;
- route calculation method set to Standard (OsmAnd's fast HH shortcuts are precomputed
  for the car profile and ignore these profiles' priorities).

Works on OsmAnd for Android and iOS (tested on OsmAnd iOS 5.4.8).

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
`osmand-moto.osf` (fixed name for the "latest" download link). OsmAnd ignores the file
name and identifies the plugin by its id, so installing either one replaces any earlier
version. The plugin version is derived from the tag.

## Layout

| Path | Contents |
|------|----------|
| `routing/` | OsmAnd routing config (`routing.xml` format) |
| `rendering/` | OsmAnd rendering style |
| `plugin/` | Plugin metadata and profile definitions used to build the `.osf` |
| `scripts/` | Build scripts (plugin bundle; later curvature preprocessing and maps) |
| `tools/` | Development tools: profile checker and route comparison (Java, OsmAnd router) |
| `.github/workflows/` | Release workflow |

## License

Map data © OpenStreetMap contributors, available under the Open Database License (ODbL).
