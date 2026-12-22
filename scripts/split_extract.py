#!/usr/bin/env python3
"""Split a large extract into parts that MapCreator can process one by one.

usage: split_extract.py SRC OUTDIR --region ID [--part NAME] [--regions-file FILE]

Writes OUTDIR/<part>.pbf for every part of the region's "split" in maps/regions.json, or only for
--part. The result depends only on SRC and the configuration, so parts written by different
machines from the same extract fit together. The parts are joined after generation with
`utilities.sh merge-index OUT --address PART...` (see build_region.sh).

"split" is {"admin_level": "6", "parts": {"<part>": ["<boundary name>", ...], ...}}. The names are
those of the administrative boundaries of that level; list all of them, each in one part.

Rules, and why:
- The cut follows administrative borders. merge-index keeps only one of two cities with the same
  id, so a city must not have streets in both parts.
- A way goes to exactly one part, by its first located node, else its roads would be duplicated.
  Points outside every boundary (sea, islands, across the border) go to the nearest part.
- Multipolygons and buildings go whole to one part. Boundaries, restrictions and street relations
  go to every part they touch, with all their member ways: MapCreator loses the addresses of a
  municipality whose boundary is not closed.
- Only member ways are added that way, never nodes: a place node copied to two parts would make
  merge-index drop one of the two cities.
- Other relations (routes, mostly) go to every part they touch, with the members present there.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import osmium
import shapely
from osmium.osm import NODE, RELATION, WAY

REGIONS_FILE = Path(__file__).resolve().parent.parent / "maps" / "regions.json"
ONE_PART = {"multipolygon", "building"}
EVERY_PART = {"boundary", "restriction", "associatedStreet", "street", "site"}
SIMPLIFY_DEG = 0.002  # only for the distance of points outside every boundary

_t0 = time.time()


def log(*args):
    print(f"[split {time.time() - _t0:6.1f}s]", *args, flush=True)


def load_config(regions_file: Path, region_id: str) -> dict:
    for r in json.loads(regions_file.read_text(encoding="utf-8")):
        if r["id"] == region_id:
            if "split" not in r:
                raise ValueError(f"region {region_id} has no \"split\" in {regions_file}")
            return r["split"]
    raise ValueError(f"unknown region {region_id}")


def read_relations(src, split):
    """All relations as (id, type, [(member type, ref)]), and the outer ways of each boundary."""
    part_of = {name: part for part, names in split["parts"].items() for name in names}
    rels, outer = [], {}
    for r in osmium.FileProcessor(str(src), RELATION):
        t = r.tags
        rels.append((r.id, (t.get("type") or "").split(":")[0], [(m.type, m.ref) for m in r.members]))
        name = t.get("name")
        if (name in part_of and t.get("boundary") == "administrative"
                and t.get("admin_level") == split["admin_level"]):
            outer.setdefault(name, set()).update(
                m.ref for m in r.members if m.type == "w" and m.role in ("outer", ""))
    missing = sorted(set(part_of) - set(outer))
    if missing:
        raise ValueError(f"boundaries not found in the extract: {', '.join(missing)}")
    return rels, outer


def read_ways(src, wanted):
    """Ids and first located point of every way, and the lines of the wanted ones."""
    ids, lon, lat, lines = [], [], [], {}
    only_ways = osmium.filter.EntityFilter(WAY)
    for w in osmium.FileProcessor(str(src), NODE | WAY).with_locations().with_filter(only_ways):
        first = next((n.location for n in w.nodes if n.location.valid()), None)
        ids.append(w.id)
        lon.append(first.lon if first else np.nan)
        lat.append(first.lat if first else np.nan)
        if w.id in wanted:
            lines[w.id] = [(n.lon, n.lat) for n in w.nodes if n.location.valid()]
    return ids, np.array(lon), np.array(lat), lines


def part_polygons(split, outer, lines):
    """One (multi)polygon per part, in configuration order."""
    polygons = []
    for names in split["parts"].values():
        shapes = []
        for name in names:
            strings = [shapely.LineString(lines[i]) for i in sorted(outer[name]) if len(lines.get(i, ())) > 1]
            faces, _, dangles, _ = shapely.polygonize_full(strings) if strings else (None,) * 4
            if faces is None or faces.is_empty or not dangles.is_empty:
                raise ValueError(f"the boundary of {name} is not closed in the extract")
            shapes.append(shapely.union_all(list(faces.geoms)))
        polygons.append(shapely.union_all(shapes))
    return polygons


def assign(polygons, lon, lat):
    """Index of the part of each point: the one that contains it, else the nearest one."""
    part = np.full(len(lon), -1, dtype=np.int16)
    for i, poly in enumerate(polygons):
        shapely.prepare(poly)
        part[(part < 0) & shapely.contains_xy(poly, lon, lat)] = i
    located = ~np.isnan(lon)
    rest = np.flatnonzero((part < 0) & located)
    if len(rest):
        points = shapely.points(lon[rest], lat[rest])
        coarse = [shapely.simplify(p, SIMPLIFY_DEG) for p in polygons]
        for p in coarse:
            shapely.prepare(p)
        part[rest] = np.argmin([shapely.distance(p, points) for p in coarse], axis=0)
    part[~located] = 0
    return part


def write_part(src, dst, index, rels, way_part, node_part):
    ids = osmium.IdTracker()
    for i, p in way_part.items():
        if p == index:
            ids.add_way(i)
    for i, p in node_part.items():
        if p == index:
            ids.add_node(i)
    incomplete = []
    for rid, kind, members in rels:
        parts = [way_part[ref] if t == "w" else node_part[ref] for t, ref in members
                 if (t == "w" and ref in way_part) or (t == "n" and ref in node_part)]
        if kind in ONE_PART:
            parts = parts[:1]
        if index not in (parts or [0]):  # a relation without known members goes to the first part
            continue
        if kind in ONE_PART or kind in EVERY_PART:
            ids.add_relation(rid)
            for t, ref in members:
                if t == "w" and ref in way_part:
                    ids.add_way(ref)
        else:
            incomplete.append(rid)
    ids.complete_backward_references(str(src), relation_depth=0)  # nodes of the ways
    for rid in incomplete:  # after completing, so that their members are not pulled in
        ids.add_relation(rid)
    with osmium.SimpleWriter(str(dst), overwrite=True) as writer:
        osmium.apply(str(src), ids.id_filter(), writer)


def split_extract(src: Path, outdir: Path, split: dict, only: str = None) -> list:
    parts = list(split["parts"])
    if only is not None and only not in parts:
        raise ValueError(f"unknown part {only!r} (parts: {', '.join(parts)})")
    rels, outer = read_relations(src, split)
    log(len(rels), "relations,", len(outer), "boundaries")
    way_ids, lon, lat, lines = read_ways(src, set().union(*outer.values()))
    polygons = part_polygons(split, outer, lines)
    way_part = dict(zip(way_ids, assign(polygons, lon, lat).tolist()))
    log(len(way_part), "ways assigned")
    node_ids, lon, lat = [], [], []
    for n in osmium.FileProcessor(str(src), NODE).with_filter(osmium.filter.EmptyTagFilter()):
        node_ids.append(n.id)
        lon.append(n.lon)
        lat.append(n.lat)
    node_part = dict(zip(node_ids, assign(polygons, np.array(lon, float), np.array(lat, float)).tolist()))
    log(len(node_part), "tagged nodes assigned")
    outdir.mkdir(parents=True, exist_ok=True)
    written = []
    for index, name in enumerate(parts):
        if only in (None, name):
            dst = outdir / f"{name}.pbf"
            write_part(src, dst, index, rels, way_part, node_part)
            log("wrote", dst)
            written.append(dst)
    return written


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("src", type=Path)
    ap.add_argument("outdir", type=Path)
    ap.add_argument("--region", required=True)
    ap.add_argument("--part", help="write only this part")
    ap.add_argument("--regions-file", type=Path, default=REGIONS_FILE)
    a = ap.parse_args(argv)
    try:
        split_extract(a.src, a.outdir, load_config(a.regions_file, a.region), a.part)
    except ValueError as err:
        sys.exit(f"error: {err}")


if __name__ == "__main__":
    main()
