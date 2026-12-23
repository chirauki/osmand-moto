#!/usr/bin/env bash
# Build one curvature-tagged OsmAnd map.
#
# usage: build_region.sh <region-id> <workdir> [--part <part> | --merge]
#
# Produces <workdir>/out/<Id>_moto.obf.zip and <workdir>/out/<Id>_moto.json (build metadata).
#
# A region with "split" in maps/regions.json is too big for one MapCreator run: its extract is cut
# along administrative borders (split_extract.py), each part is generated on its own, and the
# parts are merged. Without options all of that happens here, in one go. The maps workflow
# spreads the same steps over several machines:
#   --part <part>  download, tag, cut and generate one part: <workdir>/parts/<part>/
#   --merge        merge the parts found in <workdir>/parts, validate and package
#
# Env:
#   MC_HOME          OsmAndMapCreator directory (required)
#   JAVA_HEAP        heap for MapCreator. Unset: the region's "java_heap" in maps/regions.json, else 10g.
#                    A value set here always wins.
#   PART_JOBS        parts generated at the same time (default: as many as fit in 3/4 of the memory,
#                    counting the heap plus 2 GB for each; at least 1)
#   PYTHON           interpreter with tools/curvature/requirements.txt installed (default: <repo>/.venv/bin/python, else python3)
#   WIKIDATA_MAPPING_URL / WIKIRANKING_MAPPING_URL
#                    wiki databases. Respected if set; defaults to the OsmAnd builder URLs.
#                    An http(s) value is downloaded once into $WIKI_CACHE (default <repo>/data/wiki)
#                    and MapCreator is given the local file (it would otherwise re-download
#                    2.1 GB + 1 GB into the working directory on every run). A value that is
#                    not http is used as a local path.
#   SKIP_WIKI=1      do not use the wiki databases (reported as "skipped")
#   DEM_CACHE        downloaded elevation tiles, about 40 MB per 1x1 degree cell (default <repo>/data/dem)
#   FORCE_DOWNLOAD=1 re-download the extract even if it is already in <workdir>/src
#
# Works with GNU and BSD userland (Linux runners and macOS).
set -euo pipefail

usage() { echo "usage: $0 <region-id> <workdir> [--part <part> | --merge]" >&2; exit 2; }
MODE=all
ONLY_PART=
case $#:${3:-} in
  2:) ;;
  3:--merge) MODE=merge ;;
  4:--part) MODE=part; ONLY_PART=$4 ;;
  *) usage ;;
esac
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
DEM_CACHE=${DEM_CACHE:-$ROOT/data/dem}
WIKIDATA_MAPPING_URL=${WIKIDATA_MAPPING_URL:-https://builder.osmand.net/basemap/web-maps/wikidata_mapping.sqlitedb}
WIKIRANKING_MAPPING_URL=${WIKIRANKING_MAPPING_URL:-https://builder.osmand.net/basemap/web-maps/wiki_ranking.sqlitedb}

# Region must exist in maps/regions.json.
"$PYTHON" -I -c '
import json, sys
ids = [r["id"] for r in json.load(open(sys.argv[1], encoding="utf-8"))]
sys.exit(0 if sys.argv[2] in ids else 1)' "$ROOT/maps/regions.json" "$ID" \
  || { echo "error: unknown region id '$ID' (not in maps/regions.json)" >&2; exit 1; }

# The parts of a split region, in order; empty for the others.
PARTS=$("$PYTHON" -I -c '
import json, sys
for r in json.load(open(sys.argv[1], encoding="utf-8")):
    if r["id"] == sys.argv[2]:
        print(" ".join(r.get("split", {}).get("parts", {})))' "$ROOT/maps/regions.json" "$ID")
if [ "$MODE" != all ] && [ -z "$PARTS" ]; then
  echo "error: region '$ID' is not split (no \"split\" in maps/regions.json)" >&2; exit 1
fi
if [ "$MODE" = part ]; then
  case " $PARTS " in
    *" $ONLY_PART "*) PARTS=$ONLY_PART ;;
    *) echo "error: unknown part '$ONLY_PART' of $ID (parts: $PARTS)" >&2; exit 1 ;;
  esac
fi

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
MERGE_HEAP=6g   # merging Portugal peaked at 3.6 GB RSS
SRC=$WORK/src
GEN=$WORK/gen
OUT=$WORK/out
META=$WORK/meta
PARTS_DIR=$WORK/parts
rm -rf "$GEN" "$OUT" "$META"
case $MODE in
  all) rm -rf "$PARTS_DIR" ;;
  part) rm -rf "${PARTS_DIR:?}/$ONLY_PART" ;;   # other parts may have been built here already
esac
mkdir -p "$SRC" "$GEN" "$OUT" "$META"

# ---- timing and peak RSS, GNU time (-v, kB) or BSD time (-l, bytes) ----
if /usr/bin/time -v true >/dev/null 2>&1; then TIME_FLAG=-v; else TIME_FLAG=-l; fi
timed() { # timed <step> <cmd...>; writes $META/<step>.sec and $META/<step>.time (raw time output)
  local step=$1; shift
  local t0 t1 rc=0
  t0=$(date +%s)
  /usr/bin/time "$TIME_FLAG" -o "$META/$step.time" "$@" || rc=$?
  t1=$(date +%s)
  echo $((t1 - t0)) > "$META/$step.sec"
  return $rc
}
log() { echo "[build_region $ID] $*"; }

# prepare: steps 1 to 4, once per machine. Sets LAST_MODIFIED, TAGGED, RT and WIKI_STATUS.
prepare() {
  # ---- 1. download the extract ----
  local url=https://builder.osmand.net/osm-extract/$ID/$ID.pbf
  local pbf=$SRC/$ID.pbf hdr=$SRC/$ID.headers
  if [ -f "$pbf" ] && [ -s "$hdr" ] && [ -z "${FORCE_DOWNLOAD:-}" ]; then
    log "reusing $pbf (set FORCE_DOWNLOAD=1 to refresh)"
  else
    log "downloading $url"
    timed download curl -fL --retry 3 -sS -D "$hdr.tmp" -o "$pbf.tmp" "$url"
    mv "$pbf.tmp" "$pbf"; mv "$hdr.tmp" "$hdr"
  fi
  [ -f "$META/download.sec" ] || echo 0 > "$META/download.sec"
  # Last-Modified of the final response (redirect chains repeat headers; take the last one).
  LAST_MODIFIED=$(tr -d '\r' < "$hdr" | awk -F': ' 'tolower($1)=="last-modified"{v=$2} END{print v}')
  [ -n "$LAST_MODIFIED" ] || { echo "error: no Last-Modified header from $url" >&2; exit 1; }

  # ---- 2. tag roads ----
  TAGGED=$WORK/$ID.tagged.pbf
  log "tagging curvature"
  PYTHONPATH=$ROOT/tools/curvature timed tag \
    "$PYTHON" -m osmand_curvature "$pbf" "$TAGGED" --stats "$META/tagger_stats.json"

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
}

# generate <pbf> <gen dir> <log> <step>: step 5. Leaves <gen dir>/$NAME.obf, updates WIKI_STATUS.
generate() {
  local pbf=$1 gen=$2 genlog=$3 step=$4
  local in=$gen/$NAME.osm.pbf
  mkdir -p "$gen"
  cp "$pbf" "$in"
  log "preparing elevation tiles ($step)"
  timed "elevation${step#generate}" "$PYTHON" "$ROOT/scripts/elevation_tiles.py" "$pbf" "$gen/srtm" --cache "$DEM_CACHE"
  log "generating OBF ($step, heap $JAVA_HEAP)"
  if ! ( cd "$gen" && JAVA_OPTS="-Xms64M -Xmx$JAVA_HEAP" timed "$step" \
        bash "$MC_HOME/utilities.sh" generate-obf "$in" --rendering-types="$RT" \
        --srtm="$gen/srtm" --max-height-tiles-in-ram=100 ) >"$genlog" 2>&1; then
    tail -n 30 "$genlog" >&2
    echo "error: generate-obf failed (log: $genlog)" >&2
    exit 1
  fi
  rm -rf "$gen/srtm"
  # MapCreator: first letter capitalised, extension stripped
  [ -f "$gen/$NAME.obf" ] || { echo "error: expected $gen/$NAME.obf, found: $(ls "$gen")" >&2; exit 1; }

  if [ "$WIKI_STATUS" = configured ]; then
    if grep -q "Using local wikidata database" "$genlog"; then
      WIKI_STATUS=used; log "wiki databases used"
    elif grep -qi "wikidata\|wiki_mapping\|wikiranking" "$genlog" && grep -q "ERROR\|Exception" "$genlog"; then
      WIKI_STATUS=failed; log "WIKI FAILED: see $genlog"
    else
      WIKI_STATUS=not_triggered
      log "WARNING: wiki step did not run (no wikidata/wikipedia tags met in the input?)"
    fi
  fi
  if [ "$WIKI_STATUS" = failed ]; then exit 1; fi
}

# metadata <json> <wiki status> <last modified> <step...>: seconds and memory of the steps run here
metadata() {
  "$PYTHON" -I - "$META" "$JAVA_HEAP" "$@" <<'PY'
import json, os, re, sys
meta, heap, js, wiki, lm, *steps = sys.argv[1:]

def rss_mb(path):
    if not os.path.exists(path):
        return None
    t = open(path).read()
    m = re.search(r"Maximum resident set size \(kbytes\): (\d+)", t)   # GNU, kB
    if m:
        return round(int(m.group(1)) / 1024)
    m = re.search(r"(\d+)\s+maximum resident set size", t)              # BSD, bytes
    return round(int(m.group(1)) / 1048576) if m else None

name = lambda s: s.split("-")[0]   # generate-north -> generate
doc = {
    "extract_last_modified": lm,
    "seconds": {name(s): int(open(f"{meta}/{s}.sec").read()) for s in steps
                if os.path.exists(f"{meta}/{s}.sec")},
    "peak_rss_mb_steps": {name(s): rss_mb(f"{meta}/{s}.time") for s in steps},
    "java_heap": heap,
    "wiki": wiki,
}
json.dump(doc, open(js, "w"), indent=2)
PY
}

# generate_part <part>: cut parts/<part>.pbf into parts/<part>/{$NAME.obf,part.json}
generate_part() {
  local part=$1
  generate "$PARTS_DIR/$part.pbf" "$GEN/$part" "$WORK/generate-obf-$part.log" "generate-$part"
  mkdir -p "$PARTS_DIR/$part"
  mv "$GEN/$part/$NAME.obf" "$PARTS_DIR/$part/"
  metadata "$PARTS_DIR/$part/part.json" "$WIKI_STATUS" "$LAST_MODIFIED" download tag split "elevation-$part" "generate-$part"
  rm -rf "${GEN:?}/$part" "$PARTS_DIR/$part.pbf"
  log "part $part done"
}

part_jobs() { # how many MapCreator runs fit in memory
  local kb
  case $JAVA_HEAP in *[!0-9]*g | *[!g]) echo 1; return ;; esac   # not a plain "<n>g"
  if [ -r /proc/meminfo ]; then kb=$(awk '/^MemTotal/{print $2}' /proc/meminfo)
  else kb=$(($(sysctl -n hw.memsize) / 1024)); fi
  local each=$((${JAVA_HEAP%g} + 2))
  local n=$((kb * 3 / 4 / 1048576 / each))
  if [ "$n" -lt 1 ]; then echo 1; else echo "$n"; fi
}

# Generate every part in $PARTS, a few at a time. Each runs in its own process group, so that
# stopping this script (Ctrl-C included) or a failed part also stops the other MapCreators.
PIDS=
stop_parts() { local p; for p in $PIDS; do kill -TERM -- "-$p" 2>/dev/null || true; done; PIDS=; }
generate_parts() {
  local jobs part pid left=$PARTS
  jobs=${PART_JOBS:-$(part_jobs)}
  log "parts: $PARTS ($jobs at a time)"
  trap stop_parts EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  while [ -n "$left" ]; do
    # shellcheck disable=SC2086 # part names have no spaces
    set -- $left
    set -m
    while [ $# -gt 0 ] && [ "$(echo $PIDS | wc -w)" -lt "$jobs" ]; do
      part=$1; shift
      ( trap - EXIT INT TERM; generate_part "$part" ) </dev/null &
      PIDS="$PIDS $!"
    done
    set +m
    left=$*
    for pid in $PIDS; do
      wait "$pid" || { echo "error: a part of $ID failed" >&2; exit 1; }
    done
    PIDS=
  done
}

# merge_parts: join parts/*/$NAME.obf into gen/$NAME.obf. Sets LAST_MODIFIED and WIKI_STATUS.
merge_parts() {
  local part info
  set --
  for part in $PARTS; do
    [ -f "$PARTS_DIR/$part/$NAME.obf" ] && [ -f "$PARTS_DIR/$part/part.json" ] \
      || { echo "error: part '$part' of $ID is missing in $PARTS_DIR" >&2; exit 1; }
    set -- "$@" "$PARTS_DIR/$part"
  done
  # Parts built on different machines must come from the same extract.
  info=$("$PYTHON" -I -c '
import json, sys
docs = [json.load(open(p + "/part.json")) for p in sys.argv[1:]]
dates = {d["extract_last_modified"] for d in docs}
if len(dates) != 1:
    sys.exit("error: the parts come from different extracts: " + ", ".join(sorted(dates)))
wiki = sorted({d["wiki"] for d in docs})
print(dates.pop())
print("used" if wiki == ["not_triggered", "used"] else "+".join(wiki))' "$@")
  LAST_MODIFIED=$(printf '%s\n' "$info" | sed -n 1p)
  WIKI_STATUS=$(printf '%s\n' "$info" | sed -n 2p)
  log "merging: $PARTS"
  # Only --address. Never --poi: it mixes up the towns of the POIs (they point to the wrong
  # entries of the merged table). With neither option merge-index rebuilds both.
  if ! ( cd "$GEN" && JAVA_OPTS="-Xms64M -Xmx$MERGE_HEAP" timed merge \
        bash "$MC_HOME/utilities.sh" merge-index "$GEN/$NAME.obf" --address "${@/%//$NAME.obf}" \
      ) >"$WORK/merge.log" 2>&1; then
    tail -n 30 "$WORK/merge.log" >&2
    echo "error: merge-index failed (log: $WORK/merge.log)" >&2
    exit 1
  fi
  [ -s "$GEN/$NAME.obf" ] || { echo "error: merge-index wrote no $GEN/$NAME.obf" >&2; exit 1; }
}

[ "$MODE" = merge ] || prepare
if [ -z "$PARTS" ]; then
  generate "$TAGGED" "$GEN" "$WORK/generate-obf.log" generate
  metadata "$META/build.json" "$WIKI_STATUS" "$LAST_MODIFIED" download tag elevation generate
else
  if [ "$MODE" != merge ]; then
    log "cutting the extract"
    set --
    [ "$MODE" = all ] || set -- --part "$ONLY_PART"
    timed split "$PYTHON" "$ROOT/scripts/split_extract.py" "$TAGGED" "$PARTS_DIR" --region "$ID" ${1+"$@"}
    generate_parts
    if [ "$MODE" = part ]; then log "done: $PARTS_DIR/$ONLY_PART"; exit 0; fi
  fi
  merge_parts
  metadata "$META/build.json" "$WIKI_STATUS" "$LAST_MODIFIED" merge
fi
OBF=$GEN/$NAME.obf

# ---- 6. validate ----
log "validating"
"$PYTHON" "$ROOT/scripts/validate_obf.py" "$OBF" "$ID" --work "$WORK/validate" --write-counts "$META/tag_counts.json"

# ---- 7. package and metadata ----
ZIP=$OUT/$NAME.obf.zip
# shellcheck disable=SC2086 # part names have no spaces
"$PYTHON" -I - "$OBF" "$ZIP" "$OUT/$NAME.json" "$ID" "$META" "$PARTS_DIR" $PARTS <<'PY'
import email.utils, json, os, sys, zipfile
obf, zp, js, rid, meta, parts_dir, *parts = sys.argv[1:]
with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(obf, os.path.basename(obf))

build = json.load(open(f"{meta}/build.json"))
parts = {p: json.load(open(f"{parts_dir}/{p}/part.json")) for p in parts}
counts = json.load(open(f"{meta}/tag_counts.json"))
lm = build["extract_last_modified"]
rss = [v for d in [build, *parts.values()] for v in d["peak_rss_mb_steps"].values() if v is not None]
doc = {
    "region": rid,
    "extract_last_modified": lm,
    "timestamp": int(email.utils.parsedate_to_datetime(lm).timestamp()),
    "containerSize": os.path.getsize(zp),
    "contentSize": os.path.getsize(obf),
    "tag_counts": {str(k): counts.get(str(k), 0) for k in range(1, 5)},
    "seconds": build["seconds"],
    # peak of the heaviest step (a MapCreator JVM); per step below
    "peak_rss_mb": max(rss),
    "peak_rss_mb_steps": build["peak_rss_mb_steps"],
    "java_heap": build["java_heap"],
    "wiki": build["wiki"],
}
if parts:
    doc["parts"] = {p: {k: d[k] for k in ("seconds", "peak_rss_mb_steps", "java_heap", "wiki")}
                    for p, d in parts.items()}
    doc["java_heap"] = next(iter(parts.values()))["java_heap"]   # of the parts; the merge needs less
json.dump(doc, open(js, "w"), indent=2)
open(js, "a").write("\n")
PY
log "done: $ZIP"
cat "$OUT/$NAME.json"
