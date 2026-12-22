"""build_region.sh on split regions, with a fake MapCreator: argument checks and the merge step."""
import json
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "build_region.sh"
NAME = "Portugal_europe_moto"
DATE = "Tue, 01 Dec 2026 00:00:00 GMT"


@pytest.fixture
def run(tmp_path):
    mc = tmp_path / "mc"
    mc.mkdir()
    # Records its arguments, then fails: the scripts stop before validation, which needs Java.
    (mc / "utilities.sh").write_text(f'echo "$@" > "{tmp_path}/mc-args"\necho fake failure\nexit 3\n')

    def run(*args):
        env = {k: v for k, v in os.environ.items() if k != "JAVA_HEAP"}
        p = subprocess.run(["bash", str(SCRIPT), args[0], str(tmp_path / "work"), *args[1:]],
                           env={**env, "MC_HOME": str(mc)}, capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr
    return run


def add_part(tmp_path, part, date=DATE):
    d = tmp_path / "work" / "parts" / part
    d.mkdir(parents=True)
    (d / f"{NAME}.obf").write_text(part)
    (d / "part.json").write_text(json.dumps({"extract_last_modified": date, "wiki": "used"}))


@pytest.mark.parametrize("args", [("--part",), ("--parts", "north"), ("--merge", "north"), ("north",)])
def test_bad_options_print_usage(run, args):
    rc, out = run("portugal_europe", *args)
    assert rc == 2 and "usage:" in out


def test_unknown_part_fails(run):
    rc, out = run("portugal_europe", "--part", "east")
    assert rc == 1 and "unknown part 'east'" in out and "north south" in out


@pytest.mark.parametrize("args", [("--part", "north"), ("--merge",)])
def test_region_without_split_fails(run, args):
    rc, out = run("andorra_europe", *args)
    assert rc == 1 and "is not split" in out


def test_merge_with_a_missing_part_fails(run, tmp_path):
    add_part(tmp_path, "north")
    rc, out = run("portugal_europe", "--merge")
    assert rc == 1 and "part 'south' of portugal_europe is missing" in out
    assert not (tmp_path / "mc-args").exists()


def test_merge_of_parts_from_different_extracts_fails(run, tmp_path):
    add_part(tmp_path, "north")
    add_part(tmp_path, "south", "Fri, 01 Jan 2027 00:00:00 GMT")
    rc, out = run("portugal_europe", "--merge")
    assert rc == 1 and "different extracts" in out
    assert not (tmp_path / "mc-args").exists()


def test_merge_rebuilds_addresses_but_never_pois(run, tmp_path):
    add_part(tmp_path, "north")
    add_part(tmp_path, "south")
    rc, out = run("portugal_europe", "--merge")
    assert rc == 1 and "fake failure" in out and "merge-index failed" in out
    work = (tmp_path / "work").resolve()
    assert (tmp_path / "mc-args").read_text().split() == [
        "merge-index", f"{work}/gen/{NAME}.obf", "--address",
        f"{work}/parts/north/{NAME}.obf", f"{work}/parts/south/{NAME}.obf"]
    assert (work / "parts/north" / f"{NAME}.obf").exists()   # kept, to retry
