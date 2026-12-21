#!/usr/bin/env python3
"""Import the preferences of an exported OsmAnd profile as the bundle's base preferences.

Export a profile from OsmAnd (Settings > profile > Export) and run:

    import_base_profile.py Export.osf [--out plugin/base_prefs.json]

Every bundle profile starts from these preferences (widgets, units, voice, map layers...),
because OsmAnd does not copy the parent profile's settings into an imported custom profile.
Some keys are dropped because the bundle sets them per profile or they would defeat a
profile's purpose (see EXCLUDED).
"""
import argparse
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

EXCLUDED = {
    "renderer": "set by the bundle (DMD2 Topo)",
    "route_calculation_method": "set by the bundle (Standard)",
    "prouting_avoid_motorway": "would make moto_fast avoid motorways; touring and curvy penalise them already",
}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("export", type=Path, help="profile export (.osf) from OsmAnd")
    ap.add_argument("--out", type=Path, default=ROOT / "plugin" / "base_prefs.json")
    args = ap.parse_args()

    with zipfile.ZipFile(args.export) as z:
        manifest = json.loads(z.read("items.json"))
        profiles = [i for i in manifest["items"] if i.get("type") == "PROFILE"]
        if len(profiles) != 1:
            sys.exit(f"expected one profile in the export, found {len(profiles)}")
        item = profiles[0]
        prefs = json.loads(z.read(item["file"]))

    kept = {k: v for k, v in sorted(prefs.items()) if k not in EXCLUDED}
    args.out.write_text(json.dumps(kept, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    key = item["appMode"].get("stringKey")
    print(f"{args.out}: {len(kept)} preferences from profile '{key}' "
          f"(dropped: {', '.join(k for k in EXCLUDED if k in prefs) or 'none'})")


if __name__ == "__main__":
    main()
