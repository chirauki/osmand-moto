import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import select_regions as sr  # noqa: E402

REGIONS = [
    {"id": "andorra_europe", "runner": "github"},
    {"id": "portugal_europe", "runner": "local"},
    {"id": "spain_madrid_europe", "runner": "github"},
]


def test_empty_input_selects_all_github_regions():
    want = (["andorra_europe", "spain_madrid_europe"], ["portugal_europe"])
    assert sr.select(REGIONS, "") == want
    assert sr.select(REGIONS, " , ") == want


def test_subset_keeps_only_listed_ignoring_spaces_and_duplicates():
    assert sr.select(REGIONS, " andorra_europe,andorra_europe ,") == (["andorra_europe"], [])


def test_listed_local_region_is_not_built():
    assert sr.select(REGIONS, "portugal_europe,andorra_europe") == (
        ["andorra_europe"], ["portugal_europe"])


def test_unknown_region_fails_and_names_it():
    with pytest.raises(ValueError, match="atlantis_europe"):
        sr.select(REGIONS, "andorra_europe,atlantis_europe")


def test_nothing_to_build_fails():
    with pytest.raises(ValueError, match="publish_local.sh"):
        sr.select(REGIONS, "portugal_europe")


def test_split_region_gets_one_job_per_part():
    regions = [{"id": "a", "runner": "github"},
               {"id": "b", "runner": "github", "split": {"parts": {"north": ["N"], "south": ["S"]}}}]
    assert sr.jobs(regions, ["a", "b"]) == ([
        {"name": "a", "region": "a", "part": ""},
        {"name": "b-north", "region": "b", "part": "north"},
        {"name": "b-south", "region": "b", "part": "south"}], ["b"])
    assert sr.jobs(regions, ["a"]) == ([{"name": "a", "region": "a", "part": ""}], [])


def test_main_prints_one_json_line_and_notes_local_on_stderr(tmp_path, capsys):
    f = tmp_path / "regions.json"
    f.write_text(json.dumps(REGIONS))
    sr.main(["--regions", "", "--file", str(f)])
    out, err = capsys.readouterr()
    assert out == (
        'builds=[{"name": "andorra_europe", "region": "andorra_europe", "part": ""}, '
        '{"name": "spain_madrid_europe", "region": "spain_madrid_europe", "part": ""}]\n'
        'split=[]\n')
    assert "portugal_europe" in err and "publish_local.sh" in err


def test_main_unknown_region_exits_with_clear_message(tmp_path):
    f = tmp_path / "regions.json"
    f.write_text(json.dumps(REGIONS))
    with pytest.raises(SystemExit, match="unknown region"):
        sr.main(["--regions", "nope", "--file", str(f)])
