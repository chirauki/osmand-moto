#!/usr/bin/env python3
"""Validate a curvature-tagged OBF. Exit 1 unless all checks pass.

usage: validate_obf.py <obf> <region-id> [--mc-home DIR] [--work DIR] [--write-counts FILE]

Checks:
  1. the routing section has roads tagged osmand_curvature 1, 2, 3 and 4 (inspector.sh -vrouting),
  2. at least 90 % of the roads, bridges and tunnels aside, have heights (osmand_ele_start),
  3. the file size is within +-25 % of the official map's contentSize
     (https://download.osmand.net/get_indexes?gzip=true),
  4. a smoke route with profile moto_curvy succeeds (tools/route-compare/RouteCompare.java).

Per-region exceptions live in maps/regions.json, never as global relaxations:
  "smoke_min_km": minimum distance of the smoke points (Ceuta and Melilla are too small for 20 km;
                  maps/regions.json documents it, tests/test_regions.py enforces it).
"""
import argparse
import gzip
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG_URL = "https://download.osmand.net/get_indexes?gzip=true"
TOLERANCE = 0.25
MIN_WITH_HEIGHTS = 0.9  # Catalunya has 99 %; cells without a tile (sea) have none
PROFILE = "moto_curvy"

ROAD_RE = re.compile(r"^Road (\d+) ")
QUOTED_RE = re.compile(r'"[^"]*"')  # name="..." values may contain anything
TAG_RE = re.compile(r"\bosmand_curvature='([1-4])'")
SUCCESS_RE = re.compile(r"== " + PROFILE + r": [\d.,]+ km")


def official_name(region_id):
    return region_id[:1].upper() + region_id[1:] + "_2.obf.zip"


def count_tags(lines):
    """From `inspector -vrouting` output (one road per line): roads per curvature class, and
    (roads with heights, roads that should have them). MapCreator gives none to bridges and tunnels."""
    seen = set()
    counts = {str(c): 0 for c in range(1, 5)}
    heights = {}
    for line in lines:
        m = ROAD_RE.match(line)
        if not m:
            continue
        line = QUOTED_RE.sub('""', line)
        if " highway='" in line and " bridge='" not in line and " tunnel='" not in line:
            heights[m.group(1)] = " osmand_ele_start='" in line
        t = TAG_RE.search(line)
        if t and m.group(1) not in seen:
            seen.add(m.group(1))
            counts[t.group(1)] += 1
    return counts, (sum(heights.values()), len(heights))


def official_content_size(catalog_xml, region_id):
    name = official_name(region_id)
    for el in ET.fromstring(catalog_xml).iter():
        if el.get("type") == "map" and el.get("name") == name:
            return int(el.get("contentSize"))
    return None


def size_within(size, official, tol=TOLERANCE):
    return abs(size - official) <= tol * official


def inspect_counts(mc_home, obf, cwd):
    cmd = ["bash", str(Path(mc_home) / "inspector.sh"), "-vrouting", "-vroutingdetail", str(obf)]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         text=True, encoding="utf-8", errors="replace", cwd=cwd)  # MapCreator drops regions.ocbf in cwd
    result = count_tags(p.stdout)  # streamed: the output is huge
    if p.wait() != 0:
        raise RuntimeError("inspector.sh failed")
    return result


def fetch_catalog():
    with urllib.request.urlopen(CATALOG_URL, timeout=120) as r:
        data = r.read()
    try:
        data = gzip.decompress(data)
    except OSError:
        pass  # already plain XML
    return data


def smoke_route(mc_home, obf, smoke, work):
    work = Path(work)
    build = work / "route-compare-build"
    build.mkdir(parents=True, exist_ok=True)
    lib = f"{mc_home}/lib/*"
    subprocess.run(["javac", "-d", str(build), "-cp", lib,
                    str(ROOT / "tools/route-compare/RouteCompare.java")], check=True)
    cp = f"{lib}{os.pathsep}{build}"
    cmd = ["java", "-Xmx4g", "-cp", cp, "RouteCompare",
           str(ROOT / "routing/moto_curvy_offroad.xml"), str(obf),
           f"{smoke[0]},{smoke[1]}", f"{smoke[2]},{smoke[3]}", str(work / "route"), PROFILE]
    r = subprocess.run(cmd, cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = r.stdout + r.stderr
    ok = r.returncode == 0 and SUCCESS_RE.search(r.stdout) is not None
    return ok, out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("obf", type=Path)
    ap.add_argument("region_id")
    ap.add_argument("--mc-home", default=os.environ.get("MC_HOME"))
    ap.add_argument("--work", type=Path, help="scratch dir (default: temporary)")
    ap.add_argument("--write-counts", type=Path, help="write the tag counts JSON here")
    a = ap.parse_args(argv)
    if not a.mc_home:
        print("error: MC_HOME or --mc-home required", file=sys.stderr)
        return 2

    regions = {r["id"]: r for r in json.loads((ROOT / "maps/regions.json").read_text(encoding="utf-8"))}
    if a.region_id not in regions:
        print(f"error: unknown region {a.region_id}", file=sys.stderr)
        return 2
    region = regions[a.region_id]
    problems = []

    work = a.work or Path(tempfile.mkdtemp(prefix="validate_obf_"))
    work.mkdir(parents=True, exist_ok=True)
    work = work.resolve()
    obf = a.obf.resolve()
    counts, (with_heights, roads) = inspect_counts(a.mc_home, obf, work)
    print(f"osmand_curvature roads per class: {counts}")
    print(f"roads with heights: {with_heights} of {roads}")
    if with_heights < MIN_WITH_HEIGHTS * roads:
        problems.append(f"only {with_heights} of {roads} roads have heights")
    if a.write_counts:
        a.write_counts.write_text(json.dumps(counts) + "\n")
    missing = [c for c, n in counts.items() if n == 0]
    if missing:
        problems.append(f"no roads tagged osmand_curvature={','.join(missing)}")

    size = obf.stat().st_size
    official = official_content_size(fetch_catalog(), a.region_id)
    if official is None:
        problems.append(f"{official_name(a.region_id)} not found in the official catalog")
    else:
        print(f"size {size} vs official contentSize {official} ({size / official - 1:+.1%})")
        if not size_within(size, official):
            problems.append(f"size {size} outside +-{TOLERANCE:.0%} of official {official}")

    ok, out = smoke_route(a.mc_home, obf, region["smoke"], work)
    print(next((l for l in out.splitlines() if "== " + PROFILE in l), "(no route summary)"))
    if not ok:
        problems.append("smoke route with " + PROFILE + " failed:\n" + out[-1500:])

    if problems:
        for p in problems:
            print("FAIL:", p, file=sys.stderr)
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
