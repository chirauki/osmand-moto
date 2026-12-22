#!/usr/bin/env bash
# Build one region on the Mac and publish it: for regions with runner "local" in
# maps/regions.json, or to replace a region that failed in the maps workflow. A region with "split"
# is built in parts and merged, as in the workflow (see build_region.sh).
#
# usage: MC_HOME=<OsmAndMapCreator dir> publish_local.sh <region-id>
#
# Needs `gh` logged in with write access, and push access to `origin`. The map goes to the release
# of its extract's month. Nothing is published unless build_region.sh succeeds, which includes
# validation (validate_obf.py). Do not run it while the maps workflow is publishing.
#
# Env: as build_region.sh, plus
#   WORK             work directory, default <repo>/build/publish-<region-id>
#   FORCE_DOWNLOAD   defaults to 1 here (always a fresh extract); set it empty to reuse one
# The wiki databases in data/wiki are never refreshed once downloaded: delete them to update.
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: $0 <region-id>" >&2; exit 2; }
ID=$1
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
: "${MC_HOME:?MC_HOME must point to the OsmAndMapCreator directory}"
WORK=${WORK:-$ROOT/build/publish-$ID}
export FORCE_DOWNLOAD=${FORCE_DOWNLOAD-1}

# Before the build, which can take hours.
gh auth status >/dev/null || { echo "error: gh is not logged in (gh auth login)" >&2; exit 1; }

"$ROOT/scripts/build_region.sh" "$ID" "$WORK" \
  || { echo "error: build or validation of $ID failed; nothing published" >&2; exit 1; }
"$ROOT/scripts/publish_maps.sh" "$WORK/out"
