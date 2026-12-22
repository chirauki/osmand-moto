# route-compare

Calculates a route with OsmAnd's Java router for one or more profiles and prints distance,
time, a curviness index (sum of heading changes per km, ignoring vertices closer than 15 m)
and the distance per road type and road ref. Writes one GPX per profile.

Uses standard A* routing without HH shortcuts, like the phone with the route calculation
method set to "Standard".

Requires JDK 17, an OsmAndMapCreator build (for `lib/*.jar`) and an OBF map of the area:

    MC=/path/to/OsmAndMapCreator
    javac -d build -cp "$MC/lib/*" RouteCompare.java
    java -Xmx4g -cp "$MC/lib/*:build" RouteCompare ../../routing/moto_curvy_offroad.xml \
        Spain_catalunya_europe_2.obf 41.2244,1.7257 42.1036,1.8456 out \
        moto_fast moto_touring moto_curvy

## Reference runs (2026-12-22, curvature-tagged Catalunya map)

Vilanova i la Geltrú → Berga (`41.2244,1.7257 42.1036,1.8456`):

| Calimoto | km | time | OsmAnd profile | km | time | curviness |
|---|---|---|---|---|---|---|
| Fast | 122 | 1:26 | `moto_fast` | 121 | 1:22 | 78 °/km |
| No highway | 137 | 2:05 | `moto_touring` | 139 | 2:03 | 217 °/km |
| Winding | 207 | 3:09 | `moto_curvy` | 163 | 3:20 | 359 °/km |

The fast and touring rows are from 2026-12-21 on the official map. Before the retune
`moto_curvy` gave 156 km, 2:50 and 281 °/km.

Santa Coloma de Queralt → Tremp (`41.532726,1.384171 42.165828,0.895295`):

| Calimoto | km | time | OsmAnd profile | km | time | curviness |
|---|---|---|---|---|---|---|
| Winding | 126 | 2:00 | `moto_curvy` | 118 | 1:58 | 195 °/km |

`moto_curvy` is 21 % shorter than Calimoto on the first route, outside the 15 % target of the
plan. This was accepted: it already takes longer than Calimoto, and the goal is bends, not distance.
