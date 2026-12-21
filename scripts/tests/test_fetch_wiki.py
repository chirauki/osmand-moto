import http.server
import subprocess
import threading
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "fetch_wiki.sh"
DATA = bytes(range(256)) * 400  # 102400 bytes


class Handler(http.server.BaseHTTPRequestHandler):
    log = []
    truncate = False

    def log_message(self, *a):
        pass

    def _head(self, status, start, total):
        self.send_response(status)
        self.send_header("Content-Length", str(total - start))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{total - 1}/{total}")
        self.end_headers()

    def do_HEAD(self):
        Handler.log.append("HEAD")
        self._head(200, 0, len(DATA))

    def do_GET(self):
        rng = self.headers.get("Range")
        Handler.log.append(f"GET {rng}")
        start = int(rng.split("=")[1].rstrip("-")) if rng else 0
        if start >= len(DATA):  # like real servers: a Range past the end is 416
            self.send_response(416)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self._head(206 if rng else 200, start, len(DATA))
        body = DATA[start:]
        self.wfile.write(body[: len(body) // 2] if Handler.truncate else body)
        self.wfile.flush()


@pytest.fixture
def server():
    Handler.log = []
    Handler.truncate = False
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/db.sqlitedb"
    srv.shutdown()


def run(url, cache):
    return subprocess.run([str(SCRIPT), url, str(cache)], capture_output=True, text=True)


def test_resumes_truncated_part(server, tmp_path):
    (tmp_path / "db.sqlitedb.part").write_bytes(DATA[:1000])
    r = run(server, tmp_path)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == str(tmp_path / "db.sqlitedb")
    assert (tmp_path / "db.sqlitedb").read_bytes() == DATA
    assert not (tmp_path / "db.sqlitedb.part").exists()


def test_complete_part_is_not_requested_again(server, tmp_path):
    (tmp_path / "db.sqlitedb.part").write_bytes(DATA)
    r = run(server, tmp_path)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "db.sqlitedb").read_bytes() == DATA
    assert not any(l.startswith("GET") for l in Handler.log)  # would be a 416


def test_failed_download_is_not_promoted(server, tmp_path):
    Handler.truncate = True
    r = run(server, tmp_path)
    assert r.returncode != 0
    assert not (tmp_path / "db.sqlitedb").exists()
    # and a later run resumes the kept .part instead of trusting it
    Handler.truncate = False
    r = run(server, tmp_path)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "db.sqlitedb").read_bytes() == DATA


def test_failure_aborts_a_set_e_caller(server, tmp_path):
    Handler.truncate = True
    r = subprocess.run(["bash", "-c", f'set -euo pipefail; X=$("{SCRIPT}" "{server}" "{tmp_path}"); echo REACHED'],
                       capture_output=True, text=True)
    assert r.returncode != 0 and "REACHED" not in r.stdout


def test_local_path_and_missing(tmp_path):
    f = tmp_path / "x.db"
    f.write_bytes(b"1")
    assert run(str(f), tmp_path).stdout.strip() == str(f)
    assert run(str(tmp_path / "nope.db"), tmp_path).returncode != 0
