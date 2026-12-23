#!/usr/bin/env python3
"""Build the OsmAnd plugin bundle (.osf) from plugin/plugin.json.

An .osf is a zip with an items.json manifest (format version 3) plus the files it lists.
The bundle declares one custom plugin; every other item carries its pluginId, so OsmAnd
installs them as part of the plugin and removes them when the plugin is removed:

- PLUGIN item: id, localized name/description, version and regionsJson (the map
  download section, fed by the maps.json index that scripts/make_index.py builds).
- FILE items: the routing config (subtype routing_config) and the map style
  (subtype rendering_style), stored under routing/ and rendering/ in the zip.
- PROFILE items: one custom profile per router, derived from Motorcycle, with a
  profile_<key>.json holding its preferences: the base preferences imported from a
  real profile export (plugin/base_prefs.json, see import_base_profile.py), then the
  bundle defaults (map style, route calculation method), then per-profile overrides.

The style file name must not contain '-' or '_': OsmAnd registers an external style
under its file name with those characters replaced by spaces, so DMD2Topo.render.xml
is selected with renderer=DMD2Topo.

Format details come from OsmAnd's SettingsItemsFactory, PluginSettingsItem,
FileSettingsItem and ProfileSettingsItem.

Usage: build_osf.py [--version vX.Y.Z] [--out dist/osmand-moto.osf]
"""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OSF_FORMAT_VERSION = 3  # SettingsHelper.VERSION
PROFILE_ORDER_START = 100  # after OsmAnd's built-in profiles


def plugin_version(tag: str) -> int:
    """Map a vMAJOR.MINOR.PATCH tag to the integer version OsmAnd stores for plugins."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", tag)
    if not m:
        sys.exit(f"version must look like v1.2.3, got {tag!r}")
    major, minor, patch = map(int, m.groups())
    return major * 10000 + minor * 100 + patch


def check_routing(path: Path, routers: list) -> None:
    """Fail early: OsmAnd silently deletes a routing file it cannot parse."""
    root = ET.parse(path).getroot()
    if root.tag != "osmand_routing_config":
        sys.exit(f"{path}: root element is {root.tag}, expected osmand_routing_config")
    defined = {p.get("name") for p in root.findall("routingProfile")}
    for p in root.findall("routingProfile"):
        params = {x.get("id") for x in p.findall("parameter")}
        used = {e.get("param") for e in p.iter("if") if e.get("param")}
        if used - params:
            sys.exit(f"{path}: profile {p.get('name')} uses undeclared params {used - params}")
    missing = set(routers) - defined
    if missing:
        sys.exit(f"{path}: plugin profiles reference missing routers {missing}")


def check_rendering(path: Path, renderer: str) -> None:
    style_key = path.name[: -len(".render.xml")]
    if "-" in style_key or "_" in style_key:
        sys.exit(f"{path}: use a file name without '-' or '_' (OsmAnd turns them into spaces)")
    if renderer != style_key:
        sys.exit(f"renderer preference {renderer!r} does not match style file {path.name}")
    root = ET.parse(path).getroot()
    if root.tag != "renderingStyle":
        sys.exit(f"{path}: root element is {root.tag}, expected renderingStyle")


MAP_ITEM_FIELDS = ["filename", "downloadurl", "timestamp", "containerSize", "contentSize", "name",
                  "firstsubname", "secondsubname", "type"]


def check_downloads(d: dict) -> None:
    """Fail early: a malformed download section only shows up as an empty list on the phone."""
    url = d.get("indexUrl")
    if not isinstance(url, str) or not url.startswith("https://"):
        sys.exit(f"downloads.indexUrl must be an https URL, got {url!r}")
    name = d.get("name")
    if not isinstance(name, dict) or not isinstance(name.get(""), str) or not name[""]:
        sys.exit("downloads.name must be an object with a non-empty \"\" entry")


def regions_json(plugin_id: str, d: dict) -> list:
    """Download section of the PLUGIN item (OsmAnd's regionsJson): maps listed in a JSON index."""
    return [{
        "scope-id": plugin_id,
        "path": plugin_id,
        "type": "map",
        "name": d["name"],
        "items-url": {
            "url": d["indexUrl"],
            "format": "json",
            "items-path": "items",
            "mapping": {k: f"@{k}" for k in MAP_ITEM_FIELDS},
        },
    }]


def build(version: str, out: Path) -> None:
    spec = json.loads((ROOT / "plugin" / "plugin.json").read_text(encoding="utf-8"))
    plugin_id = spec["pluginId"]
    routing = ROOT / spec["routing"]
    rendering = ROOT / spec["rendering"]
    routing_name = routing.name

    defaults = spec["profileDefaults"]
    base_prefs = {}
    if defaults.get("basePrefs"):
        base_prefs = json.loads((ROOT / defaults["basePrefs"]).read_text(encoding="utf-8"))

    check_routing(routing, [p["router"] for p in spec["profiles"]])
    check_rendering(rendering, defaults["prefs"]["renderer"])
    check_downloads(spec["downloads"])

    items = [{
        "type": "PLUGIN",
        "pluginId": plugin_id,
        "version": plugin_version(version),
        "name": spec["name"],
        "description": spec["description"],
        "regionsJson": regions_json(plugin_id, spec["downloads"]),
    }]
    files = {}  # zip entry name -> bytes

    for rel, subtype in ((spec["routing"], "routing_config"), (spec["rendering"], "rendering_style")):
        items.append({"type": "FILE", "pluginId": plugin_id, "file": rel, "subtype": subtype})
        files[rel] = (ROOT / rel).read_bytes()

    for order, p in enumerate(spec["profiles"], start=PROFILE_ORDER_START):
        app_mode = dict(defaults.get("appMode", {}))
        app_mode.update({
            "stringKey": p["key"],
            "userProfileName": p["name"],
            "parent": defaults["parent"],
            "iconName": p["icon"],
            "iconColor": p["color"],
            "routingProfile": f"{routing_name}/{p['router']}",
            # Must be "default". Without it the profile inherits its parent's
            # derived profile ("motorcycle"), and OsmAnd then builds the router
            # by that name; our routing file has no such router, so OsmAnd iOS
            # dereferences a null router and crashes on every start.
            "derivedProfile": "default",
            "routeService": "OSMAND",
            "order": order,
        })
        prefs_file = f"profile_{p['key']}.json"
        items.append({"type": "PROFILE", "pluginId": plugin_id, "file": prefs_file, "appMode": app_mode})
        prefs = {**base_prefs, **defaults["prefs"], **p.get("prefs", {})}
        files[prefs_file] = json.dumps(prefs, ensure_ascii=False, indent=2).encode("utf-8")

    manifest = {"version": OSF_FORMAT_VERSION, "items": items}
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("items.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        for name, data in files.items():
            z.writestr(name, data)
    print(f"built {out} ({out.stat().st_size} bytes): plugin {plugin_id} {version}, "
          f"{len(spec['profiles'])} profiles, {len(files) - len(spec['profiles'])} files")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", default="v0.0.0", help="release tag, vMAJOR.MINOR.PATCH")
    ap.add_argument("--out", type=Path, default=ROOT / "dist" / "osmand-moto.osf")
    args = ap.parse_args()
    build(args.version, args.out)


if __name__ == "__main__":
    main()
