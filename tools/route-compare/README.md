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
| Winding | 207 | 3:09 | `moto_curvy` | 181 | 3:57 | 414 °/km |

The fast and touring rows are from 2026-12-21 on the official map.

Santa Coloma de Queralt → Tremp (`41.532726,1.384171 42.165828,0.895295`):

| Calimoto | km | time | OsmAnd profile | km | time | curviness |
|---|---|---|---|---|---|---|
| Winding | 126 | 2:00 | `moto_curvy` | 129 | 2:06 | 201 °/km |

It shares 80 % of Calimoto's track (within 40 m).

Mealhada → Águeda, Portugal (`40.37823,-8.45243 40.57850,-8.44380`, curvature-tagged Portugal map):

| Calimoto | km | time | OsmAnd profile | km | time | curviness |
|---|---|---|---|---|---|---|
| Winding | 47 | 0:45 | `moto_curvy` | 37 | 0:43 | 249 °/km |

The first two are within the 15 % distance target of the plan; the third is 22 % shorter.

### Why straight primaries are penalised more than straight secondaries

With 0.35 for untagged primaries and 0.4 for untagged secondaries, Mealhada → Águeda took the
straight national road (24 km, 73 % primary) instead of the twisty ER 336: about 40 % of that
road is untagged, and those stretches cost as much per km as the national road, on a route nearly
twice as long. With 0.2 and 0.5:

| Route | before | after |
|---|---|---|
| Vilanova → Berga | 163 km, 3:20, 359 °/km | 181 km, 3:57, 414 °/km |
| Santa Coloma → Tremp | 118 km, 1:58, 195 °/km, 60 % shared | 129 km, 2:06, 201 °/km, 80 % shared |
| Mealhada → Águeda | 24 km, 0:27, 153 °/km | 37 km, 0:43, 249 °/km |
| Coimbra → Aveiro | 67 km, 1:16, 238 °/km | 68 km, 1:15, 233 °/km |
| Porto → Braga | 68 km, 1:25, 310 °/km | 66 km, 1:22, 287 °/km |
