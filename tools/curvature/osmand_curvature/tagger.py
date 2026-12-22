"""Tag drivable ways of an OSM extract with osmand_curvature (1-4).

Prepass: collect ways that are members of relations other than routes (never split: only route
relations are rewritten with the pieces, and a boundary or multipolygon would be left open).
Pass 1: score every drivable way, split it where the curvature class changes
and write changed ways (and rewritten route relations) to an .osc file.
Pass 2: merge the .osc into the extract with libosmium.
"""
import json
import tempfile
import time
from collections import defaultdict
from pathlib import Path

import osmium
from osmium.osm import mutable

from .score import classify, density, to_xy
from .split import cut_indices

TAG = "osmand_curvature"
REPORT_HW = frozenset(("trunk", "primary", "secondary", "tertiary"))
MIN_WAY_M = 100.0
DRIVABLE = frozenset((
    "motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link",
    "secondary", "secondary_link", "tertiary", "tertiary_link", "unclassified",
    "residential", "living_street", "service", "track",
))


class _Prepass(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.unsplittable = set()

    def relation(self, r):
        if r.tags.get("type", "") != "route":
            self.unsplittable.update(m.ref for m in r.members if m.type == "w")


class _Tagger(osmium.SimpleHandler):
    def __init__(self, osc, unsplittable):
        super().__init__()
        self.writer = osmium.SimpleWriter(str(osc), overwrite=True)
        self.unsplittable = unsplittable
        self.max_way = 0
        self.roads = 0
        self.split_ways = 0
        self.new_ways = 0
        self.km = defaultdict(lambda: defaultdict(float))
        self.ref_km = defaultdict(lambda: defaultdict(float))  # ref -> class -> km
        self.pending = []   # (orig_id, index, mutable.Way) of extra pieces
        self.splits = {}    # orig way id -> [piece ids in node order]
        self.flushed = False

    def _tags(self, w, cls):
        tags = {t.k: t.v for t in w.tags if t.k != TAG}
        if cls:
            tags[TAG] = str(cls)
        return tags

    def way(self, w):
        self.max_way = max(self.max_way, w.id)
        hw = w.tags.get("highway", "")
        if hw not in DRIVABLE:
            return
        self.roads += 1
        try:
            locs = [(n.lon, n.lat) for n in w.nodes]
        except osmium.InvalidLocationError:
            return
        if len(locs) < 2:
            return
        refs = [n.ref for n in w.nodes]
        xy = to_xy(locs)
        cuts = [] if w.id in self.unsplittable else cut_indices(xy)
        bounds = [0] + cuts + [len(xy) - 1]
        classes = []
        for a, b in zip(bounds, bounds[1:]):
            length, d = density(xy[a:b + 1])
            cls = classify(d) if length >= MIN_WAY_M else 0
            classes.append(cls)
            self.km[hw][cls] += length / 1000.0
            ref = w.tags.get("ref")
            if ref and hw in REPORT_HW:
                self.ref_km[ref][cls] += length / 1000.0
        if not cuts:
            if classes[0] or TAG in w.tags:
                self.writer.add_way(mutable.Way(
                    w, tags=self._tags(w, classes[0]), version=(w.version or 0) + 1))
            return
        self.split_ways += 1
        self.new_ways += len(cuts)
        self.splits[w.id] = [w.id]
        self.writer.add_way(mutable.Way(
            w, nodes=refs[:bounds[1] + 1], tags=self._tags(w, classes[0]),
            version=(w.version or 0) + 1))
        for k in range(1, len(classes)):
            self.splits[w.id].append(None)  # id assigned in _flush
            piece = mutable.Way(w, nodes=refs[bounds[k]:bounds[k + 1] + 1],
                                tags=self._tags(w, classes[k]), version=1)
            self.pending.append((w.id, k, piece))

    def _flush(self):
        """Allocate ids for the extra pieces now that the max way id is known."""
        self.flushed = True
        next_id = self.max_way + 1
        for orig, k, piece in self.pending:
            self.splits[orig][k] = next_id
            piece.id = next_id
            self.writer.add_way(piece)
            next_id += 1
        self.pending = []

    def relation(self, r):
        if not self.flushed:
            self._flush()
        if r.tags.get("type", "") != "route":
            return
        if not any(m.type == "w" and m.ref in self.splits for m in r.members):
            return
        members = []
        for m in r.members:
            if m.type == "w" and m.ref in self.splits:
                members += [("w", pid, m.role) for pid in self.splits[m.ref]]
            else:
                members.append((m.type, m.ref, m.role))
        self.writer.add_relation(mutable.Relation(
            r, members=members, version=(r.version or 0) + 1))

    def finish(self):
        if not self.flushed:
            self._flush()
        self.writer.close()


def tag_extract(src, dst, stats=None, refs=None):
    src, dst = Path(src), Path(dst)
    t0 = time.time()
    pre = _Prepass()
    pre.apply_file(str(src))
    t1 = time.time()

    with tempfile.TemporaryDirectory() as tmp:
        osc = Path(tmp) / "curvature.osc"
        tagger = _Tagger(osc, pre.unsplittable)
        tagger.apply_file(str(src), locations=True, idx="flex_mem")
        tagger.finish()
        t2 = time.time()

        merger = osmium.MergeInputReader()
        merger.add_file(str(osc))
        reader = osmium.io.Reader(str(src))
        writer = osmium.io.Writer(str(dst), reader.header(), overwrite=True)
        merger.apply_to_reader(reader, writer)
        writer.close()
        reader.close()
    t3 = time.time()

    result = {
        "roads": tagger.roads,
        "split_ways": tagger.split_ways,
        "new_ways": tagger.new_ways,
        "km": {hw: {str(c): round(per[c], 3) for c in range(5)}
               for hw, per in sorted(tagger.km.items())},
        "seconds": {"prepass": round(t1 - t0, 2), "score": round(t2 - t1, 2),
                    "merge": round(t3 - t2, 2)},
    }
    if stats is not None:
        Path(stats).write_text(json.dumps(result, indent=2) + "\n")
    if refs is not None:
        Path(refs).write_text(json.dumps(
            {ref: {str(c): round(per[c], 3) for c in range(5)}
             for ref, per in sorted(tagger.ref_km.items())}, indent=2) + "\n")
    return result
