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

## Reference run (2026-12-21): Vilanova i la Geltrú → Berga

| Calimoto | km | time | OsmAnd profile | km | time | curviness |
|---|---|---|---|---|---|---|
| Fast | 122 | 1:26 | `moto_fast` | 121 | 1:22 | 78 °/km |
| No highway | 137 | 2:05 | `moto_touring` | 139 | 2:03 | 217 °/km |
| Winding | 207 | 3:09 | `moto_curvy` | 156 | 2:50 | 281 °/km |

Fast and touring follow the same corridors as Calimoto. Curvy stays on tertiary roads but
does not detour into the twisty hills west of Igualada like Calimoto's Winding: without a
curvature tag the router cannot tell a straight tertiary road from a twisty one.
