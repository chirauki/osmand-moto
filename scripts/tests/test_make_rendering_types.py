import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import make_rendering_types as mrt  # noqa: E402

TAG = '<routing_type tag="osmand_curvature" mode="amend"/>'

XML = """<?xml version="1.0"?>
<types>
	<category name="poi">
		<routing_type tag="not_here" mode="register"/>
	</category>
	<category name="routing">
		<!-- comment kept -->
		<routing_type tag="highway" mode="register" base="true"/>
	</category>
</types>
"""


def make_lib(tmp_path, xml):
    lib = tmp_path / "lib"
    lib.mkdir()
    with zipfile.ZipFile(lib / "OsmAnd-java-master-snapshot.jar", "w") as z:
        z.writestr("net/osmand/osm/rendering_types.xml", xml)
    return lib


def test_inserts_routing_type_once():
    out = mrt.insert_routing_type(XML)
    assert out.count(TAG) == 1
    # inside the routing category, not the poi one, and comments survive
    routing = out[out.index('<category name="routing">'):]
    assert TAG in routing
    assert "<!-- comment kept -->" in out
    # idempotent
    assert mrt.insert_routing_type(out).count(TAG) == 1


def test_fails_without_routing_category():
    with pytest.raises(mrt.MissingRoutingCategory):
        mrt.insert_routing_type('<types><category name="poi"></category></types>')


def test_cli_extracts_from_jar(tmp_path):
    lib = make_lib(tmp_path, XML)
    out = tmp_path / "rt.xml"
    r = subprocess.run([sys.executable, str(SCRIPTS / "make_rendering_types.py"), str(lib), str(out)])
    assert r.returncode == 0
    assert out.read_text().count(TAG) == 1


def test_cli_exit_code_without_category(tmp_path):
    lib = make_lib(tmp_path, "<types/>")
    r = subprocess.run([sys.executable, str(SCRIPTS / "make_rendering_types.py"), str(lib),
                        str(tmp_path / "rt.xml")], capture_output=True)
    assert r.returncode != 0
