# profile-check

Loads `routing/*.xml` with OsmAnd's own Java parser and prints, for each profile and road
type, the effective speed the router uses to compare roads:

    effective = min(maxSpeed, clamp(speed, minSpeed, maxSpeed) * priority)

Segment cost is distance / effective speed (plus turn and obstacle penalties), the same in
the Java and the native (C++) router.

Requires JDK 17 and an OsmAndMapCreator build (for `lib/*.jar`):

    MC=/path/to/OsmAndMapCreator
    javac -d build -cp "$MC/lib/*" ProfileCheck.java
    java -cp "$MC/lib/*:build" ProfileCheck ../../routing/moto_curvy_offroad.xml [avoid_motorway=true ...]
