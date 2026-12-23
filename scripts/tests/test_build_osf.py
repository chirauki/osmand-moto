import json
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import build_osf  # noqa: E402


def test_plugin_item_has_regions_json(tmp_path):
    out = tmp_path / "x.osf"
    subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "build_osf.py"),
                    "--version", "v1.0.0", "--out", str(out)], check=True)
    items = json.loads(zipfile.ZipFile(out).read("items.json"))["items"]
    plugin = next(i for i in items if i["type"] == "PLUGIN")
    rj = plugin["regionsJson"]
    assert len(rj) == 1
    assert rj[0]["scope-id"] == "osmand_moto" and rj[0]["path"] == "osmand_moto"
    assert rj[0]["type"] == "map"
    assert rj[0]["name"] == {"": "Curvature maps", "es": "Mapas con curvas"}
    assert rj[0]["items-url"] == {
        "url": "https://chirauki.github.io/osmand-moto/maps.json",
        "format": "json",
        "items-path": "items",
        "mapping": {k: f"@{k}" for k in ("filename", "downloadurl", "timestamp",
                                         "containerSize", "contentSize", "name",
                                         "firstsubname", "secondsubname", "type")},
    }


def check(tmp_path, condition):
    f = tmp_path / "r.xml"
    f.write_text(f"""<osmand_routing_config><routingProfile name="p"><parameter id="known"/>
        <way attribute="priority"><if {condition}><select value="1"/></if></way>
        </routingProfile></osmand_routing_config>""")
    build_osf.check_routing(f, ["p"])


def test_if_on_a_tag_needs_no_param(tmp_path):
    check(tmp_path, 't="osmand_curvature" v="4"')
    check(tmp_path, 'param="known"')


def test_undeclared_param_is_rejected(tmp_path):
    with pytest.raises(SystemExit, match="undeclared params"):
        check(tmp_path, 'param="unknown"')


def test_only_offroad_profiles_use_tracks():
    """Tracks take most of the memory of a search, but the offroad profiles need them."""
    root = ET.parse(ROOT / "routing" / "moto_curvy_offroad.xml").getroot()
    uses_tracks = {}
    for p in root.findall("routingProfile"):
        access = next(w for w in p.findall("way") if w.get("attribute") == "access")
        uses_tracks[p.get("name")] = any(
            s.get("t") == "highway" and s.get("v") == "track" and s.get("value") == "1"
            for s in access.iter("select"))
    assert uses_tracks == {"moto_fast": False, "moto_touring": False, "moto_curvy": False,
                           "offroad_facil": True, "offroad_medio": True}


def test_offroad_profiles_offer_a_relief_level():
    """The route menu of OsmAnd iOS cannot turn on height_obstacles without a level to choose.

    The level must be off by default: iOS would show it as chosen while the heights are not used.
    """
    root = ET.parse(ROOT / "routing" / "moto_curvy_offroad.xml").getroot()
    for p in root.findall("routingProfile"):
        params = {x.get("id"): x for x in p.findall("parameter")}
        levels = [x for x in params.values() if x.get("group") == "relief_smoothness_factor"]
        assert len(levels) == (1 if "height_obstacles" in params else 0), p.get("name")
        assert all(x.get("default") in (None, "false") for x in levels)
