#!/usr/bin/env bash
# Print the local path of a wiki database, downloading it into a cache first if needed.
#
# usage: fetch_wiki.sh <url-or-local-path> <cache-dir>
#
# A separate script (not a function) on purpose: bash ignores `set -e` inside $(...), so a
# function called as X=$(fetch_wiki ...) cannot be trusted to abort. As a process its exit
# status reaches the caller's assignment. A download is only moved into place when its size
# equals the server's Content-Length; a partial .part is kept for resuming.
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: $0 <url-or-path> <cache-dir>" >&2; exit 2; }
v=$1
cache=$2

size_of() { wc -c < "$1" | tr -d ' '; }

case "$v" in
  http://*|https://*)
    dest=$cache/$(basename "${v%%\?*}")
    mkdir -p "$cache"
    if [ -s "$dest" ]; then
      echo "wiki: cached $dest" >&2
      echo "$dest"; exit 0
    fi
    expected=$(curl -fsSIL --retry 3 "$v" | tr -d '\r' | awk -F': ' 'tolower($1)=="content-length"{v=$2} END{print v}') \
      || { echo "error: HEAD $v failed" >&2; exit 1; }
    case "$expected" in ''|*[!0-9]*) echo "error: no usable Content-Length from $v" >&2; exit 1;; esac
    part=$dest.part
    if [ -f "$part" ] && [ "$(size_of "$part")" -gt "$expected" ]; then rm -f "$part"; fi
    # A complete .part (crash before the mv) must not be requested again: the server answers 416.
    if [ ! -f "$part" ] || [ "$(size_of "$part")" -ne "$expected" ]; then
      echo "wiki: downloading $v -> $dest" >&2
      curl -fL -C - --retry 3 -sS -o "$part" "$v" || { echo "error: download of $v failed" >&2; exit 1; }
    fi
    got=$(size_of "$part")
    [ "$got" -eq "$expected" ] || { echo "error: $part has $got of $expected bytes" >&2; exit 1; }
    mv "$part" "$dest"
    echo "$dest";;
  *)
    [ -s "$v" ] || { echo "error: wiki database $v not found" >&2; exit 1; }
    echo "$v";;
esac
