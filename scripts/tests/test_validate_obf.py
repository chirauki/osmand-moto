import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import validate_obf as v  # noqa: E402

INSPECT = [
    "Binary index X.obf version = 2",
    "Road 1 osmid 10 highway='primary' osmand_curvature='3'",
    "Road 2 osmid 11 highway='path' osmand_highway_integrity_brouting='4'",
    "Road 3 osmid 12 highway='residential' name=\"osmand_curvature='1' street\"",
    "Road 4 osmid 13 highway='tertiary' osmand_curvature='1'",
    "Road 4 osmid 13 highway='tertiary' osmand_curvature='1'",
    "Road 5 osmid 14 highway='tertiary' osmand_curvature='4'",
]

CATALOG = b"""<osmand_regions>
<region type="map" name="Andorra_europe_2.obf.zip" contentSize="9900991" containerSize="1"/>
<road_region type="road_map" name="Andorra_europe_2.road.obf.zip" contentSize="6210539"/>
</osmand_regions>"""


def test_count_tags_counts_roads_once_and_ignores_noise():
    c, _ = v.count_tags(INSPECT)
    assert c == {"1": 1, "2": 0, "3": 1, "4": 1}


def test_count_roads_with_heights():
    lines = [
        "Road 1 osmid 10 highway='primary' osmand_ele_start='5'",
        "Road 1 osmid 10 highway='primary' osmand_ele_start='5'",
        "Road 2 osmid 11 highway='primary' name=\" osmand_ele_start='5' bridge='yes'\"",
        "Road 3 osmid 12 bridge='yes' highway='primary'",
        "Road 4 osmid 13 tunnel='yes' highway='primary'",
        "Road 5 osmid 14 route='ferry'",
    ]
    assert v.count_tags(lines)[1] == (1, 2)


def test_official_name_and_size():
    assert v.official_name("spain_catalunya_europe") == "Spain_catalunya_europe_2.obf.zip"
    assert v.official_content_size(CATALOG, "andorra_europe") == 9900991
    assert v.official_content_size(CATALOG, "ceuta") is None


def test_size_tolerance():
    assert v.size_within(8_496_253, 9_900_991)
    assert not v.size_within(7_000_000, 9_900_991)
    assert not v.size_within(13_000_000, 9_900_991)
