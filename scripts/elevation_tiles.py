#!/usr/bin/env python3
"""Prepare the height tiles that MapCreator needs for the roads of an extract.

usage: elevation_tiles.py SRC OUTDIR --cache DIR

Finds the 1x1 degree cells with ways that MapCreator gives heights to, downloads their Copernicus
GLO-30 tiles into the cache (about 40 MB each; they never change) and writes them to OUTDIR in the
format of `utilities.sh generate-obf --srtm=OUTDIR` (IndexHeightData.java): one N41E001.tif per
cell, uncompressed 16-bit integers.

The two grids differ. Copernicus: 3600 samples, number j at j/3600 of the cell, counted from its
north-west corner; the last row and column belong to the next tile. MapCreator: 3602 samples,
number k at (k - 0.5)/3600, the first and the last never read. So each sample written is the
average of four, and the ones on the south and east edges need the neighbouring tiles.

Open sea has no tile. MapCreator then leaves the roads of that cell without heights.
"""
import argparse
import math
import os
import struct
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import osmium
import tifffile
from osmium.osm import NODE, WAY

URL = "https://copernicus-dem-30m.s3.amazonaws.com/{0}/{0}.tif"
SIZE = 3600  # samples per degree; GLO-30 has fewer per row north of 50 degrees, not supported
WAY_KEYS = ("highway", "cycleway", "footway", "waterway", "piste:type")  # IndexHeightData.isHeightDataNeeded
ATTEMPTS = 4


def cell_name(lat, lon):
    return f"{'S' if lat < 0 else 'N'}{abs(lat):02d}{'W' if lon < 0 else 'E'}{abs(lon):03d}"


def source_name(lat, lon):
    n = cell_name(lat, lon)
    return f"Copernicus_DSM_COG_10_{n[:3]}_00_{n[3:]}_00_DEM"


def cells_with_ways(src):
    """The (lat, lon) south-west corners of the cells with nodes of those ways."""
    cells = set()
    ways = (osmium.FileProcessor(str(src), NODE | WAY).with_locations()
            .with_filter(osmium.filter.EntityFilter(WAY))
            .with_filter(osmium.filter.KeyFilter(*WAY_KEYS)))
    for w in ways:
        for n in w.nodes:
            if n.location.valid():
                cells.add((math.floor(n.lat), math.floor(n.lon)))
    return cells


def download(cell, cache, url=URL, wait=5):
    """Path of the tile in the cache, or None if there is none (open sea)."""
    path = cache / f"{source_name(*cell)}.tif"
    if path.exists():
        return path
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(url.format(source_name(*cell)), timeout=120) as r:
                data = r.read()
            break
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return None
            error = err
        except OSError as err:
            error = err
        if attempt == ATTEMPTS:
            raise RuntimeError(f"cannot download tile {cell_name(*cell)}: {error}")
        time.sleep(wait * attempt)
    part = path.with_suffix(f".{os.getpid()}.part")  # another process may share the cache
    part.write_bytes(data)
    part.replace(path)
    return path


def convert(tile, east=None, south=None, south_east=None):
    """Resample a Copernicus tile to MapCreator's grid. Without a neighbour its edge is repeated."""
    m = np.pad(tile.astype(np.float32), 1, mode="edge")
    if east is not None:
        m[1:-1, -1] = east[:, 0]
    if south is not None:
        m[-1, 1:-1] = south[0]
    if south_east is not None:
        m[-1, -1] = south_east[0, 0]
    inner = (m[:-1, :-1] + m[1:, :-1] + m[:-1, 1:] + m[1:, 1:]) / 4   # samples 0 to SIZE
    return np.rint(np.pad(inner, ((0, 1), (0, 1)), mode="edge")).astype("<i2")


def write_tiff(path, a):
    """One uncompressed strip, the simplest file that Java's ImageIO reads as signed 16 bits."""
    h, w = a.shape
    data = a.astype("<i2").tobytes()
    short, long = 3, 4
    tags = [(256, long, w), (257, long, h), (258, short, 16), (259, short, 1), (262, short, 1), (273, long, 8),
            (277, short, 1), (278, long, h), (279, long, len(data)), (339, short, 2)]
    ifd = struct.pack("<H", len(tags))
    for tag, kind, value in tags:
        ifd += struct.pack("<HHII", tag, kind, 1, value)   # little endian: a short fits as is
    Path(path).write_bytes(struct.pack("<2sHI", b"II", 42, 8 + len(data)) + data + ifd + bytes(4))


def prepare(src, outdir, cache, url=URL):
    cells = sorted(cells_with_ways(src))
    if not cells:
        raise RuntimeError(f"no ways that need heights in {src}")
    cache.mkdir(parents=True, exist_ok=True)
    outdir.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        paths = dict(zip(cells, pool.map(lambda c: download(c, cache, url), cells)))
    missing = [cell_name(*c) for c in cells if paths[c] is None]
    if len(missing) == len(cells):
        raise RuntimeError("no height tile exists for any cell of the extract")

    @lru_cache(maxsize=8)  # 52 MB each
    def read(cell):
        if paths.get(cell) is None:
            return None
        a = tifffile.imread(paths[cell])
        if a.shape != (SIZE, SIZE):
            raise RuntimeError(f"tile {cell_name(*cell)} has {a.shape} samples, not {SIZE}x{SIZE}")
        return a

    for lat, lon in cells:
        if paths[lat, lon] is not None:
            write_tiff(outdir / f"{cell_name(lat, lon)}.tif",
                       convert(read((lat, lon)), read((lat, lon + 1)), read((lat - 1, lon)), read((lat - 1, lon + 1))))
    return len(cells) - len(missing), missing


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("src", type=Path)
    ap.add_argument("outdir", type=Path)
    ap.add_argument("--cache", type=Path, required=True)
    a = ap.parse_args(argv)
    try:
        written, missing = prepare(a.src, a.outdir, a.cache)
    except RuntimeError as err:
        sys.exit(f"error: {err}")
    print(f"elevation: {written} tiles" + (f", no tile (sea) for {' '.join(missing)}" if missing else ""))


if __name__ == "__main__":
    main()
