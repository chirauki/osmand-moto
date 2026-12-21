import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_extract_changed as cec  # noqa: E402

DEC = "Tue, 01 Dec 2026 00:00:00 GMT"
NOV = "Sun, 01 Nov 2026 00:00:00 GMT"
META = "Spain_catalunya_europe_moto.json"


def release(tag, metadata, draft=False):
    return {"tag_name": tag, "draft": draft, "assets": [], "metadata": metadata}


def test_unchanged_extract_skips():
    assert cec.is_changed(DEC, DEC) is False


def test_new_extract_builds():
    assert cec.is_changed(DEC, NOV) is True


def test_no_previous_release_builds():
    assert cec.is_changed(DEC, None) is True


def test_release_month_is_the_utc_month_of_the_extract():
    assert cec.release_month(DEC) == "2026-12"
    assert cec.release_month("Tue, 01 Dec 2026 00:30:00 +0200") == "2026-11"


def test_release_month_rejects_garbage():
    with pytest.raises(ValueError):
        cec.release_month("not a date")


def test_previous_comes_from_the_newest_map_release():
    rels = [release("v9.0.0", {}),
            release("maps-2026-11", {META: {"extract_last_modified": NOV}}),
            release("maps-2026-12", {META: {"extract_last_modified": DEC}})]
    assert cec.previous_last_modified(rels) == DEC


def test_previous_is_none_without_releases_or_metadata():
    assert cec.previous_last_modified([]) is None
    # Catalunya failed in the newest release: build again rather than trust an older one.
    rels = [release("maps-2026-11", {META: {"extract_last_modified": NOV}}),
            release("maps-2026-12", {})]
    assert cec.previous_last_modified(rels) is None


def test_main_prints_github_output(monkeypatch, capsys):
    monkeypatch.setattr(cec, "fetch_last_modified", lambda url: DEC)
    monkeypatch.setattr(cec, "fetch_releases", lambda repo: [
        release("maps-2026-12", {META: {"extract_last_modified": DEC}})])
    cec.main(["--repo", "o/r"])
    assert capsys.readouterr().out == "changed=false\nmonth=2026-12\n"
