#!/usr/bin/env python3
"""Choose what the maps workflow builds. Prints two lines for $GITHUB_OUTPUT:

builds=[{"name": ..., "region": ..., "part": ...}, ...]   one job each; "part" is empty for a whole region
split=[id, ...]                                           regions whose parts must be merged afterwards

Usage: select_regions.py [--regions id,id,...]     (empty = every region with runner "github")

Regions with runner "local" are too big for a GitHub runner: they are never selected, even
if listed, and are reported on stderr. An unknown id is an error.
"""
import argparse
import json
import sys
from pathlib import Path

REGIONS_FILE = Path(__file__).resolve().parent.parent / "maps" / "regions.json"


def select(regions: list, wanted: str) -> tuple:
    """(ids to build, ids left out because they are local), both in regions.json order."""
    ids = {w.strip() for w in wanted.split(",")} - {""}
    unknown = sorted(ids - {r["id"] for r in regions})
    if unknown:
        raise ValueError(f"unknown region id(s): {', '.join(map(repr, unknown))} (see maps/regions.json)")
    chosen = [r for r in regions if not ids or r["id"] in ids]
    build = [r["id"] for r in chosen if r["runner"] == "github"]
    local = [r["id"] for r in chosen if r["runner"] != "github"]
    if not build:
        raise ValueError("nothing to build here: every selected region has runner \"local\"; "
                         "use scripts/publish_local.sh on the Mac")
    return build, local


def jobs(regions: list, build: list) -> tuple:
    """(build jobs, regions to merge): a region with "split" gets one job per part."""
    parts = {r["id"]: list(r.get("split", {}).get("parts", {})) for r in regions}
    builds = [{"name": f"{i}-{p}" if p else i, "region": i, "part": p}
              for i in build for p in parts[i] or [""]]
    return builds, [i for i in build if parts[i]]


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--regions", default="", help="comma-separated region ids")
    ap.add_argument("--file", type=Path, default=REGIONS_FILE)
    args = ap.parse_args(argv)
    try:
        regions = json.loads(args.file.read_text(encoding="utf-8"))
        build, local = select(regions, args.regions)
    except ValueError as err:
        sys.exit(f"error: {err}")
    if local:
        print(f"::notice::not built in CI (runner \"local\"): {', '.join(local)}. "
              "Build them on the Mac with scripts/publish_local.sh", file=sys.stderr)
    builds, split = jobs(regions, build)
    print(f"builds={json.dumps(builds)}")
    print(f"split={json.dumps(split)}")


if __name__ == "__main__":
    main()
