import json
from pathlib import Path

import osmium
import pytest

from osmand_curvature.tagger import tag_extract

FIXTURE = Path(__file__).parent / "fixtures" / "small.osm"
TAG = "osmand_curvature"


class Collect(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.ways = {}
        self.rels = {}

    def way(self, w):
        self.ways[w.id] = (dict(w.tags), [n.ref for n in w.nodes], w.version)

    def relation(self, r):
        self.rels[r.id] = (dict(r.tags), [(m.type, m.ref, m.role) for m in r.members])


def read(path):
    h = Collect()
    h.apply_file(str(path))
    return h


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    d = tmp_path_factory.mktemp("tag")
    dst = d / "out.osm.pbf"
    stats = d / "stats.json"
    tag_extract(FIXTURE, dst, stats)
    return read(dst), stats


def test_straight_way_untouched(out):
    ways, _ = out[0].ways, out[1]
    assert TAG not in ways[10][0]
    assert ways[10][2] == 1


def test_split_way_pieces(out):
    ways = out[0].ways
    src = read(FIXTURE).ways
    new_ids = [i for i in ways if i not in src]
    assert len(new_ids) == 1 and new_ids[0] > max(src)
    a, b = ways[20], ways[new_ids[0]]
    assert a[0]["highway"] == b[0]["highway"] == "secondary"
    assert a[0]["name"] == b[0]["name"] == "Mixed"
    assert a[1][-1] == b[1][0]
    assert a[1] + b[1][1:] == src[20][1]
    assert TAG not in a[0]
    assert int(b[0][TAG]) >= 3


def test_route_relation_lists_pieces_in_order(out):
    ways, rels = out[0].ways, out[0].rels
    new_id = max(ways)
    members = rels[100][1]
    assert members == [("w", 10, ""), ("w", 20, "forward"), ("w", new_id, "forward")]


def test_restriction_member_not_split(out):
    ways, rels = out[0].ways, out[0].rels
    assert len(ways) == 5
    assert int(ways[30][0][TAG]) >= 3
    assert [m[1] for m in rels[101][1] if m[0] == "w"] == [30, 10]


def test_non_drivable_ignored(out):
    src = read(FIXTURE).ways
    assert out[0].ways[40] == src[40]


def test_stats_json(out):
    data = json.loads(out[1].read_text())
    assert data["roads"] == 3
    assert data["split_ways"] == 1
    assert data["new_ways"] == 1
    assert set(data["km"]["secondary"]) == {"0", "1", "2", "3", "4"}
    assert set(data["seconds"]) == {"prepass", "score", "merge"}


def test_report_refs(tmp_path):
    refs = tmp_path / "refs.json"
    tag_extract(FIXTURE, tmp_path / "o.osm.pbf", refs=refs)
    data = json.loads(refs.read_text())
    assert list(data) == ["X-1"]
    per = data["X-1"]
    assert set(per) == {"0", "1", "2", "3", "4"}
    assert per["0"] > 0 and per["3"] + per["4"] > 0


@pytest.mark.parametrize("kind", ["boundary", "multipolygon", "associatedStreet"])
def test_way_in_a_non_route_relation_is_not_split(tmp_path, kind):
    # Only route relations are rewritten with the new pieces; any other one would be left open.
    src = tmp_path / "src.osm"
    src.write_text(FIXTURE.read_text().replace("</osm>", f'''
  <relation id="900" version="1">
    <member type="way" ref="20" role="outer"/>
    <tag k="type" v="{kind}"/>
  </relation>
</osm>'''))
    before, dst = read(FIXTURE), tmp_path / "out.osm.pbf"
    tag_extract(src, dst)
    after = read(dst)
    assert after.ways[20][1] == before.ways[20][1]
    assert after.rels[900][1] == [("w", 20, "outer")]
