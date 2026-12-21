#!/usr/bin/env python3
"""Tell the monthly workflow whether OsmAnd published a new extract since our last release.

Compares the Last-Modified of the Catalunya extract with the one stored in the metadata
asset of the newest maps-YYYY-MM release. Prints two lines for $GITHUB_OUTPUT:

  changed=true|false
  month=YYYY-MM        month of the extract (not of the run), which names the release

Usage: check_extract_changed.py --repo OWNER/REPO
"""
import argparse
import email.utils
import urllib.request
from datetime import timezone

from make_index import asset_name, fetch_releases, map_releases

REGION = "spain_catalunya_europe"
URL = f"https://builder.osmand.net/osm-extract/{REGION}/{REGION}.pbf"


def is_changed(last_modified: str, previous: "str | None") -> bool:
    return previous is None or last_modified != previous


def release_month(last_modified: str) -> str:
    """Month (UTC) of an HTTP date, as used in the release tag maps-YYYY-MM."""
    return email.utils.parsedate_to_datetime(last_modified).astimezone(timezone.utc).strftime("%Y-%m")


def previous_last_modified(releases: list) -> "str | None":
    """extract_last_modified of REGION in the newest map release.

    None if there is no release or the region is not in it: its build failed or never ran,
    so the caller should build.
    """
    newest = map_releases(releases)[:1]
    if not newest:
        return None
    meta = newest[0].get("metadata", {}).get(f"{asset_name(REGION)}.json")
    return meta["extract_last_modified"] if meta else None


def fetch_last_modified(url: str) -> str:
    with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60) as resp:
        value = resp.headers.get("Last-Modified")
    if not value:
        raise SystemExit(f"error: no Last-Modified header from {url}")
    return value


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", required=True, help="OWNER/REPO")
    args = ap.parse_args(argv)
    current = fetch_last_modified(URL)
    previous = previous_last_modified(fetch_releases(args.repo))
    print(f"changed={str(is_changed(current, previous)).lower()}")
    print(f"month={release_month(current)}")


if __name__ == "__main__":
    main()
