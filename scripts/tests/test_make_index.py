import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import make_index  # noqa: E402

REGIONS = [
    {"id": "andorra_europe", "name": {"": "Andorra", "es": "Andorra"}},
    {"id": "portugal_europe", "name": {"": "Portugal", "es": "Portugal"}},
]


def release(tag, names, ts=1700000000, draft=False, zip_size=10, state="uploaded", size=10):
    return {
        "tag_name": tag,
        "draft": draft,
        "assets": [{"name": n, "browser_download_url": f"https://x/{tag}/{n}", "state": state,
                    "created_at": "2026-12-23T09:11:26Z",
                    "size": zip_size if n.endswith(".zip") else 99} for n in names],
        "metadata": {n: {"timestamp": ts, "containerSize": size, "contentSize": 20}
                     for n in names if n.endswith(".json")},
    }


def both(name):
    return [f"{name}_moto.obf.zip", f"{name}_moto.json"]


def test_index_item_fields():
    idx = make_index.build_index(REGIONS, [release("maps-2026-12", both("Andorra_europe"))])
    assert set(idx) == {"generated", "items"}
    item = idx["items"][0]
    assert set(item) == {"filename", "downloadurl", "timestamp", "containerSize",
                         "contentSize", "name", "firstsubname", "secondsubname", "type"}
    assert item["filename"] == "Andorra_europe_moto.obf.zip"
    assert item["downloadurl"] == "https://x/maps-2026-12/Andorra_europe_moto.obf.zip"
    assert item["name"] == {"": "Andorra", "es": "Andorra"}
    assert item["type"] == "map"
    assert isinstance(item["timestamp"], int)
    assert (item["containerSize"], item["contentSize"]) == (10, 20)


def test_index_item_shows_publication_date_and_size():
    rel = release("maps-2026-12", both("Andorra_europe"), zip_size=384_600_000, size=384_600_000)
    item = make_index.build_index(REGIONS, [rel])["items"][0]
    assert item["firstsubname"] == {"": "Published 2026-12-23", "es": "Publicado 23/12/2026"}
    assert item["secondsubname"] == {"": "385 MB"}


def test_index_falls_back_to_previous_release():
    new = release("maps-2026-12", both("Andorra_europe"))
    old = release("maps-2026-11", both("Andorra_europe") + both("Portugal_europe"))
    items = {i["filename"]: i for i in make_index.build_index(REGIONS, [old, new])["items"]}
    assert items["Andorra_europe_moto.obf.zip"]["downloadurl"].startswith("https://x/maps-2026-12/")
    assert items["Portugal_europe_moto.obf.zip"]["downloadurl"].startswith("https://x/maps-2026-11/")


def test_zip_without_metadata_counts_as_missing():
    new = release("maps-2026-12", ["Andorra_europe_moto.obf.zip"])
    old = release("maps-2026-11", both("Andorra_europe"))
    item = make_index.build_index(REGIONS, [new, old])["items"][0]
    assert "maps-2026-11" in item["downloadurl"]


def test_region_missing_everywhere_is_omitted_and_reported(capsys):
    idx = make_index.build_index(REGIONS, [release("maps-2026-12", both("Andorra_europe"))])
    assert [i["filename"] for i in idx["items"]] == ["Andorra_europe_moto.obf.zip"]
    assert "portugal_europe" in capsys.readouterr().err


@pytest.mark.parametrize("actions", [True, False])
def test_missing_regions_are_annotated_only_in_actions(capsys, monkeypatch, actions):
    if actions:
        monkeypatch.setenv("GITHUB_ACTIONS", "true")
    else:
        monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    make_index.build_index(REGIONS, [release("maps-2026-12", both("Andorra_europe"))])
    line = next(x for x in capsys.readouterr().err.splitlines() if "portugal_europe" in x)
    assert line.startswith("::warning::" if actions else "warning: ")


def test_ignores_drafts_and_other_tags_and_sorts_by_tag():
    rels = [
        release("v1.2.3", both("Andorra_europe")),
        release("maps-2026-12", both("Andorra_europe"), draft=True),
        release("maps-2026-10", both("Andorra_europe")),
        release("maps-2026-11", both("Andorra_europe")),
    ]
    item = make_index.build_index(REGIONS, rels)["items"][0]
    assert "maps-2026-11" in item["downloadurl"]


def test_only_two_newest_releases_are_read():
    rels = [release("maps-2026-12", []), release("maps-2026-11", []),
            release("maps-2026-10", both("Andorra_europe"))]
    assert make_index.build_index(REGIONS, rels)["items"] == []


def test_no_maps_exits_nonzero_and_writes_nothing(tmp_path, monkeypatch):
    out = tmp_path / "maps.json"
    monkeypatch.setattr(make_index, "fetch_releases", lambda repo: [])
    monkeypatch.setattr(sys, "argv", ["make_index.py", "--repo", "a/b", "--out", str(out)])
    with pytest.raises(SystemExit) as e:
        make_index.main()
    assert e.value.code not in (0, None)
    assert not out.exists()


@pytest.mark.parametrize("kw", [{"zip_size": 5}, {"state": "starter"}])
def test_partial_or_mismatched_zip_falls_back_and_is_reported(kw, capsys):
    new = release("maps-2026-12", both("Andorra_europe"), **kw)
    old = release("maps-2026-11", both("Andorra_europe"))
    item = make_index.build_index(REGIONS, [new, old])["items"][0]
    assert "maps-2026-11" in item["downloadurl"]
    err = capsys.readouterr().err
    assert "Andorra_europe_moto.obf.zip" in err and "maps-2026-12" in err
