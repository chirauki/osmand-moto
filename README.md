# osmand-moto

OsmAnd plugin bundle for motorcycle riding:

- **Routing profiles** (`routing/moto_curvy_offroad.xml`):
  - Road: `moto_fast` (quickest, motorways welcome), `moto_touring` (avoids motorways and
    dual carriageways, national roads fine) and `moto_curvy` (Calimoto-like curvy roads).
  - Offroad: `offroad_facil` and `offroad_medio` (DMD2-like offroad easy/medium).
- **Map style** (`rendering/DMD2-topo.render.xml`): DMD2-like topo style, day and night.
- **Custom maps** (planned): OBF maps with a precomputed road curvature tag that the
  `moto_curvy` profile can reward. Distributed through the plugin's own download section.

## Layout

| Path | Contents |
|------|----------|
| `routing/` | OsmAnd routing config (`routing.xml` format) |
| `rendering/` | OsmAnd rendering style |
| `plugin/` | Plugin metadata and profile definitions used to build the `.osf` |
| `scripts/` | Build scripts (plugin bundle, curvature preprocessing, map generation) |

## License

Map data © OpenStreetMap contributors, available under the Open Database License (ODbL).
