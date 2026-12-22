"""split_extract.py on a synthetic country: two square districts side by side, West and East."""
import json
import sys
from pathlib import Path

import osmium
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import split_extract as se  # noqa: E402

SPLIT = {"admin_level": "6", "parts": {"west": ["West"], "east": ["East"]}}

# id: (lon, lat, tags)
NODES = {
    1: (0, 0, {}), 2: (1, 0, {}), 3: (2, 0, {}), 4: (2, 1, {}), 5: (1, 1, {}), 6: (0, 1, {}),
    10: (0.2, 0.5, {}), 11: (0.4, 0.5, {}), 12: (0.9, 0.5, {}), 13: (1.1, 0.5, {}), 14: (1.6, 0.5, {}),
    20: (0.8, 0.8, {"place": "town", "name": "Westville"}),
    21: (1.2, 0.8, {"place": "town", "name": "Eastville"}),
    22: (5, 0.5, {"place": "islet"}),       # outside, nearest to East
    30: (-1, 0.5, {}), 31: (-1.1, 0.5, {}),  # outside, nearest to West
}
# id: (nodes, tags)
WAYS = {
    100: ([1, 2], {}), 101: ([2, 5], {}), 102: ([5, 6, 1], {}),   # 101 is the shared border
    103: ([2, 3, 4, 5], {}),
    200: ([10, 11], {"highway": "primary"}),
    201: ([12, 13], {"highway": "primary"}),    # crosses, starts in West
    202: ([14, 13], {"highway": "primary"}),
    203: ([30, 31], {"highway": "track"}),
    204: ([999, 14], {"highway": "track"}),     # first node missing from the extract
}
BOUNDARY = {"type": "boundary", "boundary": "administrative", "admin_level": "6"}
# id: (members, tags)
RELATIONS = {
    1000: ([("w", 100, "outer"), ("w", 101, "outer"), ("w", 102, "outer")], {**BOUNDARY, "name": "West"}),
    1001: ([("w", 103, "outer"), ("w", 101, "outer")], {**BOUNDARY, "name": "East"}),
    # a municipality across the cut, with its place node as label
    1002: ([("w", 201, "outer"), ("w", 202, "outer"), ("n", 20, "label")],
           {"type": "boundary", "boundary": "administrative", "admin_level": "7", "name": "Both"}),
    1003: ([("w", 201, "outer"), ("w", 202, "outer")], {"type": "multipolygon", "natural": "wood"}),
    1004: ([("w", 200, ""), ("w", 201, ""), ("w", 202, "")], {"type": "route", "route": "road"}),
    1005: ([("w", 201, "from"), ("n", 13, "via"), ("w", 202, "to")],
           {"type": "restriction", "restriction": "no_left_turn"}),
    1006: ([("r", 1004, "")], {"type": "superroute"}),
}


def write(path, nodes=NODES, ways=WAYS, relations=RELATIONS):
    from osmium.osm import mutable
    with osmium.SimpleWriter(str(path), overwrite=True) as w:
        for i, (lon, lat, tags) in sorted(nodes.items()):
            w.add_node(mutable.Node(id=i, version=1, location=(lon, lat), tags=tags))
        for i, (refs, tags) in sorted(ways.items()):
            w.add_way(mutable.Way(id=i, version=1, nodes=refs, tags=tags))
        for i, (members, tags) in sorted(relations.items()):
            w.add_relation(mutable.Relation(id=i, version=1, members=members, tags=tags))
    return path


def ids(path):
    nodes, ways, rels = set(), set(), set()
    for o in osmium.FileProcessor(str(path)):
        (nodes if o.is_node() else ways if o.is_way() else rels).add(o.id)
    return nodes, ways, rels


@pytest.fixture(scope="module")
def parts(tmp_path_factory):
    d = tmp_path_factory.mktemp("split")
    west, east = se.split_extract(write(d / "src.osm.pbf"), d / "parts", SPLIT)
    assert (west.name, east.name) == ("west.pbf", "east.pbf")
    return ids(west), ids(east)


def test_nothing_is_lost(parts):
    west, east = parts
    assert west[0] | east[0] == set(NODES)
    assert west[1] | east[1] == set(WAYS)
    assert west[2] | east[2] == set(RELATIONS)


def test_ways_outside_complete_relations_are_in_one_part(parts):
    (_, west, _), (_, east, _) = parts
    assert {200, 203} <= west - east
    assert 204 in east - west


def test_points_outside_every_boundary_go_to_the_nearest_part(parts):
    west, east = parts
    assert 22 in east[0] - west[0]
    assert 203 in west[1] - east[1]


def test_boundaries_and_restrictions_are_complete_in_every_part_they_touch(parts):
    for _, ways, rels in parts:
        assert {1002, 1005} <= rels
        assert {201, 202} <= ways


def test_place_nodes_are_never_in_two_parts(parts):
    west, east = parts
    assert 20 in west[0] - east[0]
    assert 21 in east[0] - west[0]


def test_multipolygon_is_in_one_part(parts):
    west, east = parts
    assert 1003 in west[2] - east[2]


def test_route_is_in_both_parts_without_pulling_ways(parts):
    west, east = parts
    assert 1004 in west[2] & east[2]
    assert 200 not in east[1]


def test_way_nodes_are_complete(parts):
    for nodes, ways, _ in parts:
        for w in ways:
            assert set(WAYS[w][0]) - {999} <= nodes


def test_one_part_alone_equals_the_same_part_of_a_full_split(tmp_path, parts):
    written = se.split_extract(write(tmp_path / "src.osm.pbf"), tmp_path / "p", SPLIT, "east")
    assert [p.name for p in written] == ["east.pbf"]
    assert ids(written[0]) == parts[1]


def test_unknown_part_fails(tmp_path):
    with pytest.raises(ValueError, match="nowhere"):
        se.split_extract(tmp_path / "unused.pbf", tmp_path, SPLIT, "nowhere")


def test_missing_boundary_fails(tmp_path):
    src = write(tmp_path / "src.osm.pbf")
    split = {"admin_level": "6", "parts": {"west": ["West"], "east": ["East", "Atlantis"]}}
    with pytest.raises(ValueError, match="Atlantis"):
        se.split_extract(src, tmp_path / "p", split)


def test_open_boundary_fails(tmp_path):
    ways = {k: v for k, v in WAYS.items() if k != 103}
    src = write(tmp_path / "src.osm.pbf", ways=ways)
    with pytest.raises(ValueError, match="East is not closed"):
        se.split_extract(src, tmp_path / "p", SPLIT)


def test_config_errors(tmp_path):
    f = tmp_path / "regions.json"
    f.write_text(json.dumps([{"id": "a"}, {"id": "b", "split": SPLIT}]))
    assert se.load_config(f, "b") == SPLIT
    with pytest.raises(ValueError, match="no \"split\""):
        se.load_config(f, "a")
    with pytest.raises(ValueError, match="unknown region"):
        se.load_config(f, "c")
