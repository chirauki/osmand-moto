#!/usr/bin/env python3
"""Build the map download index (maps.json) the OsmAnd plugin reads from GitHub Pages.

Each region has two assets in a monthly `maps-YYYY-MM` release: `<Name>_moto.obf.zip` and
`<Name>_moto.json` (build metadata with timestamp, containerSize, contentSize). A region
counts as present in a release only if both are there; otherwise the previous release
(of the two newest) is used. Regions found nowhere are omitted and reported on stderr.
If no region has a map the script exits non-zero and writes nothing.

Usage: make_index.py --repo OWNER/REPO [--out maps.json]
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TAG_RE = re.compile(r"maps-\d{4}-\d{2}")
RELEASES_READ = 2


def asset_name(region_id: str) -> str:
    """Region id -> map base name, as build_region.sh names it (first letter capitalised)."""
    return f"{region_id[0].upper()}{region_id[1:]}_moto"


def subtitles(zip_asset: dict) -> dict:
    """Second line of a map in OsmAnd's download list: publication date and download size.

    OsmAnd never flags a plugin map as outdated, so the date is how users notice a new one. It is
    the upload date and not the OSM data date, which stays the same when a map is rebuilt.
    """
    day = datetime.date.fromisoformat(zip_asset["created_at"][:10])
    return {
        "firstsubname": {"": f"Published {day:%Y-%m-%d}", "es": f"Publicado {day:%d/%m/%Y}"},
        "secondsubname": {"": f"{zip_asset['size'] / 1e6:.0f} MB"},
    }


def map_releases(releases: list) -> list:
    """Non-draft maps-YYYY-MM releases, newest tag first."""
    ok = [r for r in releases if not r.get("draft") and TAG_RE.fullmatch(r.get("tag_name", ""))]
    return sorted(ok, key=lambda r: r["tag_name"], reverse=True)


def build_index(regions: list, releases: list) -> dict:
    """Pure index builder.

    regions: entries of maps/regions.json (`id`, `name`).
    releases: GitHub release dicts as returned by the API, each extended by the caller with
      "metadata": {"<Name>_moto.json": <parsed metadata JSON>} for the release's json assets.
      Only `tag_name`, `draft` and `assets[].name/browser_download_url/size/state/created_at` are
      used.
      A zip counts only if its state is "uploaded" and its size equals the metadata containerSize.
      Order does not matter; drafts and tags not matching maps-YYYY-MM are ignored, and only
      the two newest remaining releases are considered.
    """
    newest = map_releases(releases)[:RELEASES_READ]
    items, missing = [], []
    for region in regions:
        base = asset_name(region["id"])
        zip_name, meta_name = f"{base}.obf.zip", f"{base}.json"
        for rel in newest:
            assets = {a["name"]: a for a in rel.get("assets", [])}
            meta = rel.get("metadata", {}).get(meta_name)
            if zip_name in assets and meta_name in assets and meta is not None:
                zip_asset = assets[zip_name]
                if zip_asset.get("state") != "uploaded":
                    why = f"state is {zip_asset.get('state')!r}, not 'uploaded'"
                elif zip_asset.get("size") != meta["containerSize"]:
                    why = (f"asset size {zip_asset.get('size')} != metadata "
                           f"containerSize {meta['containerSize']}")
                else:
                    why = None
                if why:
                    print(f"warning: skipping {zip_name} in {rel['tag_name']}: {why}",
                          file=sys.stderr)
                    continue
                items.append({
                    "filename": zip_name,
                    "downloadurl": zip_asset["browser_download_url"],
                    "timestamp": int(meta["timestamp"]),
                    "containerSize": int(meta["containerSize"]),
                    "contentSize": int(meta["contentSize"]),
                    "name": region["name"],
                    **subtitles(zip_asset),
                    "type": "map",
                })
                break
        else:
            missing.append(region["id"])
    if missing:
        # In GitHub Actions, "::warning::" also shows the message on the run page.
        prefix = "::warning::" if os.environ.get("GITHUB_ACTIONS") else "warning: "
        print(f"{prefix}no map found for {len(missing)} region(s): {', '.join(missing)}",
              file=sys.stderr)
    generated = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"generated": generated, "items": items}


def fetch_releases(repo: str) -> list:
    """All releases of repo (every page), with metadata JSON of the two newest map releases."""
    out = subprocess.run(
        ["gh", "api", "--paginate", "--slurp", f"repos/{repo}/releases?per_page=100"],
        check=True, capture_output=True, text=True).stdout
    releases = [r for page in json.loads(out) for r in page]
    for rel in map_releases(releases)[:RELEASES_READ]:
        rel["metadata"] = {}
        for a in rel.get("assets", []):
            if a["name"].endswith("_moto.json"):
                with urllib.request.urlopen(a["browser_download_url"], timeout=60) as resp:
                    rel["metadata"][a["name"]] = json.load(resp)
    return releases


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", required=True, help="OWNER/REPO")
    ap.add_argument("--out", type=Path, default=Path("maps.json"))
    args = ap.parse_args()
    regions = json.loads((ROOT / "maps" / "regions.json").read_text(encoding="utf-8"))
    index = build_index(regions, fetch_releases(args.repo))
    if not index["items"]:
        sys.exit("error: no region has a map in the newest releases; not writing the index")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.out}: {len(index['items'])}/{len(regions)} regions")


if __name__ == "__main__":
    main()
