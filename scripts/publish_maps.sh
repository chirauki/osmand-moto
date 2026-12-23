#!/usr/bin/env bash
# Publish built maps: release assets, download index on gh-pages, pruning of old releases.
# Used by .github/workflows/maps.yml and scripts/publish_local.sh.
#
# usage: publish_maps.sh <dir>
#
# <dir> holds <Id>_moto.obf.zip + <Id>_moto.json pairs from build_region.sh. Each pair goes to
# release maps-YYYY-MM, the month of its extract, which is reused if it exists: only the assets
# in <dir> are replaced. Map releases are never "Latest" (that is the plugin bundle, v*).
#
# Env:
#   GITHUB_REPOSITORY    OWNER/REPO (default: the repository of the current checkout)
#   GITHUB_ACTIONS       set in CI: commit as github-actions[bot] and request a Pages build
#   PYTHON               default <repo>/.venv/bin/python, else python3
#   UPLOAD_RETRY_DELAY   seconds between upload attempts, default 20
#
# Needs an authenticated `gh`, and push access to the git remote `origin`. Works with bash 3.2.
set -euo pipefail
[ $# -eq 1 ] && [ -d "$1" ] || { echo "usage: $0 <dir>" >&2; exit 2; }
DIR=$(cd "$1" && pwd)
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$ROOT/.venv/bin/python" ]; then PYTHON=$ROOT/.venv/bin/python; else PYTHON=python3; fi
fi
REPO=${GITHUB_REPOSITORY:-$(gh repo view --json nameWithOwner --jq .nameWithOwner)}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
log() { echo "[publish_maps] $*"; }

# ---- 1. check every pair before touching anything; list "<month> <name>" ----
PYTHONPATH=$ROOT/scripts "$PYTHON" - "$DIR" > "$TMP/maps" <<'PY'
import json, sys
from pathlib import Path
from check_extract_changed import release_month
d = Path(sys.argv[1])
names = sorted({p.name.split(".")[0] for p in [*d.glob("*_moto.obf.zip"), *d.glob("*_moto.json")]})
if not names:
    sys.exit(f"error: no maps in {d}")
for name in names:
    zip_file, meta_file = d / f"{name}.obf.zip", d / f"{name}.json"
    if not (zip_file.exists() and meta_file.exists()):
        sys.exit(f"error: {name}: zip or metadata missing")
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    if zip_file.stat().st_size != meta["containerSize"]:
        sys.exit(f"error: {name}: zip size does not match its metadata")
    print(release_month(meta["extract_last_modified"]), name)
PY

# ---- 2. upload to the release of each map's month ----
upload() { # upload <tag> <file>
  local attempt
  for attempt in 1 2 3; do
    if gh release upload "$1" "$2" --repo "$REPO" --clobber </dev/null; then return 0; fi
    echo "upload of $2 failed (attempt $attempt of 3)" >&2
    sleep "${UPLOAD_RETRY_DELAY:-20}"
  done
  return 1
}
while read -r MONTH NAME; do
  TAG=maps-$MONTH
  if ! gh release view "$TAG" --repo "$REPO" >/dev/null 2>&1 </dev/null; then
    log "creating release $TAG"
    gh release create "$TAG" --repo "$REPO" --latest=false --title "Curvature maps $MONTH" \
      --notes "OsmAnd maps with the osmand_curvature routing tag, built from the $MONTH extracts. Data © OpenStreetMap contributors (ODbL). Heights: produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved. The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30." </dev/null
  fi
  log "uploading $NAME to $TAG"
  # Metadata last: it is what marks a region as present in a release.
  upload "$TAG" "$DIR/$NAME.obf.zip"
  upload "$TAG" "$DIR/$NAME.json"
done < "$TMP/maps"

# ---- 3. index on gh-pages, built with a temporary git index (no checkout needed) ----
"$PYTHON" "$ROOT/scripts/make_index.py" --repo "$REPO" --out "$TMP/maps.json"
export GIT_INDEX_FILE=$TMP/index
if [ -n "${GITHUB_ACTIONS:-}" ]; then  # elsewhere: the configured git identity
  export GIT_AUTHOR_NAME="github-actions[bot]" GIT_COMMITTER_NAME="github-actions[bot]"
  export GIT_AUTHOR_EMAIL="41898282+github-actions[bot]@users.noreply.github.com"
  export GIT_COMMITTER_EMAIL=$GIT_AUTHOR_EMAIL
fi
rc=0
git ls-remote --exit-code --heads origin refs/heads/gh-pages >/dev/null || rc=$?
MSG="Update map index"
case $rc in
  0) git fetch -q origin refs/heads/gh-pages
     PARENT=$(git rev-parse FETCH_HEAD)
     git read-tree "$PARENT";;
  2) log "creating branch gh-pages"
     PARENT="";;
  *) echo "error: cannot read origin (git ls-remote: $rc)" >&2; exit 1;;
esac
BLOB=$(git hash-object -w "$TMP/maps.json")
EMPTY=$(git hash-object -w --stdin </dev/null)
git update-index --add --cacheinfo "100644,$BLOB,maps.json" --cacheinfo "100644,$EMPTY,.nojekyll"
TREE=$(git write-tree)
if [ -n "$PARENT" ]; then
  COMMIT=$(git commit-tree "$TREE" -p "$PARENT" -m "$MSG")
else
  COMMIT=$(git commit-tree "$TREE" -m "$MSG")
fi
git push -q origin "$COMMIT:refs/heads/gh-pages"
log "index published"

# A push made with the workflow's GITHUB_TOKEN does not trigger a Pages build: ask for one.
if [ -n "${GITHUB_ACTIONS:-}" ]; then
  gh api -X POST "repos/$REPO/pages/builds" >/dev/null \
    || echo "::warning::could not request a GitHub Pages build (is Pages enabled?); maps and index are published"
fi

# ---- 4. keep the two newest map releases (the ones make_index.py reads) ----
gh api --paginate "repos/$REPO/releases?per_page=100" \
  --jq '.[] | select(.draft | not) | .tag_name' > "$TMP/tags"
{ grep -E '^maps-[0-9]{4}-[0-9]{2}$' "$TMP/tags" || true; } | sort -r | tail -n +3 > "$TMP/old"
while read -r TAG; do
  log "deleting old release $TAG"
  gh release delete "$TAG" --repo "$REPO" --cleanup-tag --yes </dev/null
done < "$TMP/old"
