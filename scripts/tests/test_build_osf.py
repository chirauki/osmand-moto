import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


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
                                         "containerSize", "contentSize", "name", "type")},
    }
