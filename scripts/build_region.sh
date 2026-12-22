#!/usr/bin/env bash
# Build one curvature-tagged OsmAnd map.
#
# usage: build_region.sh <region-id> <workdir>
#
# Produces <workdir>/out/<Id>_moto.obf.zip and <workdir>/out/<Id>_moto.json (build metadata).
#
# Env:
#   MC_HOME          OsmAndMapCreator directory (required)
#   JAVA_HEAP        heap for MapCreator. Unset: the region's "java_heap" in maps/regions.json, else 10g.
#                    A value set here always wins.
#   PYTHON           interpreter with osmium installed (default: <repo>/.venv/bin/python, else python3)
#   WIKIDATA_MAPPING_URL / WIKIRANKING_MAPPING_URL
#                    wiki databases. Respected if set; defaults to the OsmAnd builder URLs.
#                    An http(s) value is downloaded once into $WIKI_CACHE (default <repo>/data/wiki)
#                    and MapCreator is given the local file (it would otherwise re-download
#                    2.1 GB + 1 GB into the working directory on every run). A value that is
#                    not http is used as a local path.
#   SKIP_WIKI=1      do not use the wiki databases (reported as "skipped")
#   FORCE_DOWNLOAD=1 re-download the extract even if it is already in <workdir>/src
#
# Works with GNU and BSD userland (Linux runners and macOS).
set -euo pipefail

if [ $# -ne 2 ]; then
  echo "usage: $0 <region-id> <workdir>" >&2
  exit 2
fi
ID=$1
mkdir -p "$2"
WORK=$(cd "$2" && pwd)
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)

: "${MC_HOME:?MC_HOME must point to the OsmAndMapCreator directory}"
[ -f "$MC_HOME/utilities.sh" ] || { echo "error: $MC_HOME/utilities.sh not found" >&2; exit 1; }
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$ROOT/.venv/bin/python" ]; then PYTHON=$ROOT/.venv/bin/python; else PYTHON=python3; fi
fi
WIKI_CACHE=${WIKI_CACHE:-$ROOT/data/wiki}
WIKIDATA_MAPPING_URL=${WIKIDATA_MAPPING_URL:-https://builder.osmand.net/basemap/web-maps/wikidata_mapping.sqlitedb}
WIKIRANKING_MAPPING_URL=${WIKIRANKING_MAPPING_URL:-https://builder.osmand.net/basemap/web-maps/wiki_ranking.sqlitedb}

# Region must exist in maps/regions.json.
"$PYTHON" -I -c '
import json, sys
ids = [r["id"] for r in json.load(open(sys.argv[1], encoding="utf-8"))]
sys.exit(0 if sys.argv[2] in ids else 1)' "$ROOT/maps/regions.json" "$ID" \
  || { echo "error: unknown region id '$ID' (not in maps/regions.json)" >&2; exit 1; }

# Heap: explicit JAVA_HEAP, else the region's "java_heap" from regions.json, else 10g.
if [ -z "${JAVA_HEAP:-}" ]; then
  JAVA_HEAP=$("$PYTHON" -I -c '
import json, sys
for r in json.load(open(sys.argv[1], encoding="utf-8")):
    if r["id"] == sys.argv[2]:
        print(r.get("java_heap", "10g"))' "$ROOT/maps/regions.json" "$ID")
fi
echo "[build_region $ID] java heap $JAVA_HEAP"

# <Id capitalised>_moto, e.g. Spain_catalunya_europe_moto. MapCreator derives the OBF name the same way.
FIRST=$(printf %s "${ID:0:1}" | tr '[:lower:]' '[:upper:]')
NAME="${FIRST}${ID:1}_moto"
SRC=$WORK/src
GEN=$WORK/gen
OUT=$WORK/out
META=$WORK/meta
rm -rf "$GEN" "$OUT" "$META"
mkdir -p "$SRC" "$GEN" "$OUT" "$META"

# ---- timing and peak RSS, GNU time (-v, kB) or BSD time (-l, bytes) ----
if /usr/bin/time -v true >/dev/null 2>&1; then TIME_FLAG=-v; else TIME_FLAG=-l; fi
timed() { # timed <step> <cmd...>; writes $META/<step>.sec and $META/<step>.rss (raw time output)
  local step=$1; shift
  local t0 t1 rc=0
  t0=$(date +%s)
  /usr/bin/time "$TIME_FLAG" -o "$META/$step.time" "$@" || rc=$?
  t1=$(date +%s)
  echo $((t1 - t0)) > "$META/$step.sec"
  return $rc
}
log() { echo "[build_region $ID] $*"; }

# ---- 1. download the extract ----
URL=https://builder.osmand.net/osm-extract/$ID/$ID.pbf
PBF=$SRC/$ID.pbf
HDR=$SRC/$ID.headers
if [ -f "$PBF" ] && [ -s "$HDR" ] && [ -z "${FORCE_DOWNLOAD:-}" ]; then
  log "reusing $PBF (set FORCE_DOWNLOAD=1 to refresh)"
else
  log "downloading $URL"
  timed download curl -fL --retry 3 -sS -D "$HDR.tmp" -o "$PBF.tmp" "$URL"
  mv "$PBF.tmp" "$PBF"; mv "$HDR.tmp" "$HDR"
fi
[ -f "$META/download.sec" ] || echo 0 > "$META/download.sec"
# Last-Modified of the final response (redirect chains repeat headers; take the last one).
LAST_MODIFIED=$(tr -d '\r' < "$HDR" | awk -F': ' 'tolower($1)=="last-modified"{v=$2} END{print v}')
[ -n "$LAST_MODIFIED" ] || { echo "error: no Last-Modified header from $URL" >&2; exit 1; }

# ---- 2. tag roads ----
TAGGED=$WORK/$ID.tagged.pbf
STATS=$META/tagger_stats.json
log "tagging curvature"
PYTHONPATH=$ROOT/tools/curvature timed tag "$PYTHON" -m osmand_curvature "$PBF" "$TAGGED" --stats "$STATS"

# ---- 3. rendering_types.xml with the new routing tag ----
RT=$WORK/rendering_types.xml
"$PYTHON" "$ROOT/scripts/make_rendering_types.py" "$MC_HOME/lib" "$RT"

# ---- 4. wiki databases ----
WIKI_STATUS=skipped
# scripts/fetch_wiki.sh is a script, not a function: set -e does not apply inside $(...).
if [ -n "${SKIP_WIKI:-}" ]; then
  log "WIKI SKIPPED (SKIP_WIKI set): wikidata/wikipedia tags will not be completed"
  unset WIKIDATA_MAPPING_URL WIKIRANKING_MAPPING_URL
else
  WIKIDATA_MAPPING_URL=$("$ROOT/scripts/fetch_wiki.sh" "$WIKIDATA_MAPPING_URL" "$WIKI_CACHE")
  WIKIRANKING_MAPPING_URL=$("$ROOT/scripts/fetch_wiki.sh" "$WIKIRANKING_MAPPING_URL" "$WIKI_CACHE")
  export WIKIDATA_MAPPING_URL WIKIRANKING_MAPPING_URL
  WIKI_STATUS=configured
fi

# ---- 5. generate the OBF ----
IN=$GEN/${NAME}.osm.pbf
cp "$TAGGED" "$IN"
EXPECTED_OBF=$NAME.obf   # MapCreator: first letter capitalised, extension stripped
log "generating OBF (heap $JAVA_HEAP)"
GENLOG=$WORK/generate-obf.log
if ! ( cd "$GEN" && JAVA_OPTS="-Xms64M -Xmx$JAVA_HEAP" timed generate \
      bash "$MC_HOME/utilities.sh" generate-obf "$IN" --rendering-types="$RT" ) >"$GENLOG" 2>&1; then
  tail -n 30 "$GENLOG" >&2
  echo "error: generate-obf failed (log: $GENLOG)" >&2
  exit 1
fi
OBF=$GEN/$EXPECTED_OBF
[ -f "$OBF" ] || { echo "error: expected $OBF, found: $(ls "$GEN")" >&2; exit 1; }

if [ "$WIKI_STATUS" = configured ]; then
  if grep -q "Using local wikidata database" "$GENLOG"; then
    WIKI_STATUS=used; log "wiki databases used"
  elif grep -qi "wikidata\|wiki_mapping\|wikiranking" "$GENLOG" && grep -q "ERROR\|Exception" "$GENLOG"; then
    WIKI_STATUS=failed; log "WIKI FAILED: see $GENLOG"
  else
    WIKI_STATUS=not_triggered
    log "WARNING: wiki step did not run (no wikidata/wikipedia tags met in the input?)"
  fi
fi
if [ "$WIKI_STATUS" = failed ]; then exit 1; fi

# ---- 6. validate ----
log "validating"
"$PYTHON" "$ROOT/scripts/validate_obf.py" "$OBF" "$ID" --work "$WORK/validate" --write-counts "$META/tag_counts.json"

# ---- 7. package and metadata ----
ZIP=$OUT/$NAME.obf.zip
"$PYTHON" -I - "$OBF" "$ZIP" "$OUT/$NAME.json" "$ID" "$LAST_MODIFIED" "$META" "$WIKI_STATUS" "$JAVA_HEAP" <<'PY'
import email.utils, json, os, re, sys, zipfile
obf, zp, js, rid, lm, meta, wiki, heap = sys.argv[1:]
with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(obf, os.path.basename(obf))

def rss_mb(path):
    if not os.path.exists(path):
        return None
    t = open(path).read()
    m = re.search(r"Maximum resident set size \(kbytes\): (\d+)", t)   # GNU, kB
    if m:
        return round(int(m.group(1)) / 1024)
    m = re.search(r"(\d+)\s+maximum resident set size", t)              # BSD, bytes
    return round(int(m.group(1)) / 1048576) if m else None

steps = ["download", "tag", "generate"]
seconds = {s: int(open(f"{meta}/{s}.sec").read()) for s in steps if os.path.exists(f"{meta}/{s}.sec")}
rss = {s: rss_mb(f"{meta}/{s}.time") for s in steps}
counts = json.load(open(f"{meta}/tag_counts.json"))
ts = int(email.utils.parsedate_to_datetime(lm).timestamp())
doc = {
    "region": rid,
    "extract_last_modified": lm,
    "timestamp": ts,
    "containerSize": os.path.getsize(zp),
    "contentSize": os.path.getsize(obf),
    "tag_counts": {str(k): counts.get(str(k), 0) for k in range(1, 5)},
    "seconds": seconds,
    # peak of the heaviest step (the MapCreator JVM); per step below
    "peak_rss_mb": max(v for v in rss.values() if v is not None),
    "peak_rss_mb_steps": rss,
    "java_heap": heap,
    "wiki": wiki,
}
json.dump(doc, open(js, "w"), indent=2)
open(js, "a").write("\n")
PY
log "done: $ZIP"
cat "$OUT/$NAME.json"
