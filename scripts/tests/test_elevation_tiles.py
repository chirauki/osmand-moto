"""elevation_tiles.py: cells, grid conversion, TIFF format and downloads (from file:// or a fake server)."""
import http.server
import sys
import threading
from pathlib import Path

import numpy as np
import osmium
import pytest
import tifffile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import elevation_tiles as et  # noqa: E402


def write_osm(path, ways):
    """ways: [(tags, [(lon, lat), ...])]"""
    from osmium.osm import mutable
    nodes = [p for _, points in ways for p in points]
    with osmium.SimpleWriter(str(path), overwrite=True) as w:
        for i, p in enumerate(nodes, 1):
            w.add_node(mutable.Node(id=i, version=1, location=p))
        first = 1
        for i, (tags, points) in enumerate(ways, 1):
            w.add_way(mutable.Way(id=i, version=1, nodes=range(first, first + len(points)), tags=tags))
            first += len(points)
    return path


def test_names():
    assert et.cell_name(41, 1) == "N41E001"
    assert et.cell_name(-3, -10) == "S03W010"
    assert et.cell_name(0, 0) == "N00E000"
    assert et.source_name(39, -9) == "Copernicus_DSM_COG_10_N39_00_W009_00_DEM"


def test_cells_of_the_ways_with_heights_only(tmp_path):
    src = write_osm(tmp_path / "a.osm.pbf", [
        ({"highway": "track"}, [(0.9, 41.5), (1.1, 41.5)]),
        ({"waterway": "river"}, [(-0.5, 41.5), (-0.4, 41.5)]),   # west of Greenwich: cell -1
        ({"building": "yes"}, [(3.5, 43.5), (3.6, 43.5)]),
    ])
    assert et.cells_with_ways(src) == {(41, 0), (41, 1), (41, -1)}


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(et, "SIZE", 60)


def plane(lat, lon, n=60):
    """Heights 1000*lat_offset + 500*lon_offset, on the grid of a Copernicus tile; integers x 10."""
    y = lat + 1 - np.arange(n) / n
    x = lon + np.arange(n) / n
    return ((y - 41)[:, None] * 6000 + (x - 1)[None, :] * 3000).astype("f4")


def test_converted_samples_are_where_mapcreator_reads_them():
    out = et.convert(plane(41, 1), plane(41, 2), plane(40, 1), plane(40, 2))
    assert out.shape == (62, 62)
    k = np.arange(1, 61)   # the samples that MapCreator uses
    y, x = 42 - (k - 0.5) / 60, 1 + (k - 0.5) / 60
    expected = (y - 41)[:, None] * 6000 + (x - 1)[None, :] * 3000
    assert np.abs(out[1:61, 1:61] - expected).max() <= 0.51   # rounding only


def test_missing_neighbours_repeat_the_edge():
    out = et.convert(np.full((60, 60), 7.0))
    assert (out == 7).all()


def test_tiff_keeps_signed_values(tmp_path):
    a = np.array([[-5, 0, 3000], [1, 2, -32000]], dtype="i2")
    et.write_tiff(tmp_path / "t.tif", a)
    back = tifffile.imread(tmp_path / "t.tif")
    assert back.dtype == np.int16 and (back == a).all()


@pytest.fixture
def server(monkeypatch):
    """Serves .files; .errors is a list of statuses to answer first."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            s = self.server
            s.requests.append(self.path)
            status = s.errors.pop(0) if s.errors else 200
            body = s.files.get(self.path, b"") if status == 200 else b""
            self.send_response(status if body or status != 200 else 404)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    monkeypatch.setattr(et.time, "sleep", lambda s: None)
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    s.files, s.errors, s.requests = {}, [], []
    s.url = f"http://127.0.0.1:{s.server_port}/{{0}}"
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()


def test_download_retries_and_caches(server, tmp_path):
    server.files["/" + et.source_name(41, 1)] = b"tile"
    server.errors = [503, 500]
    path = et.download((41, 1), tmp_path, server.url)
    assert path.read_bytes() == b"tile" and len(server.requests) == 3
    assert et.download((41, 1), tmp_path, server.url) == path and len(server.requests) == 3
    assert [p.name for p in tmp_path.iterdir()] == [path.name]


def test_download_sea_is_not_an_error_but_a_failing_server_is(server, tmp_path):
    assert et.download((41, 5), tmp_path, server.url) is None
    server.errors = [503] * et.ATTEMPTS
    with pytest.raises(RuntimeError, match="cannot download tile N41E001"):
        et.download((41, 1), tmp_path, server.url)
    assert not list(tmp_path.iterdir())


def test_prepare(small, server, tmp_path):
    src = write_osm(tmp_path / "a.osm.pbf", [({"highway": "track"}, [(0.9, 41.5), (1.1, 41.5)])])
    tifffile.imwrite(tmp_path / "s.tif", plane(41, 1))
    server.files["/" + et.source_name(41, 1)] = (tmp_path / "s.tif").read_bytes()
    assert et.prepare(src, tmp_path / "out", tmp_path / "cache", server.url) == (1, ["N41E000"])
    assert [p.name for p in (tmp_path / "out").iterdir()] == ["N41E001.tif"]
    assert tifffile.imread(tmp_path / "out/N41E001.tif").shape == (62, 62)


def test_prepare_fails_without_any_tile(small, server, tmp_path):
    src = write_osm(tmp_path / "a.osm.pbf", [({"highway": "track"}, [(0.9, 41.5), (0.95, 41.5)])])
    with pytest.raises(RuntimeError, match="no height tile"):
        et.prepare(src, tmp_path / "out", tmp_path / "cache", server.url)
