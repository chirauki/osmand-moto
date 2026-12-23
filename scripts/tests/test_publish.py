"""Publishing scripts, run against a fake `gh` and a local bare repository as origin.

The scripts are copied into a throwaway repository, so nothing here can reach GitHub.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PUBLISHERS = [ROOT / ".github/workflows/maps.yml", ROOT / "scripts/publish_local.sh",
              ROOT / "scripts/publish_maps.sh"]
DEC = "Tue, 01 Dec 2026 00:00:00 GMT"
NOV = "Sun, 01 Nov 2026 00:00:00 GMT"

FAKE_GH = r'''
import json, os, shutil, sys
from pathlib import Path
state = Path(os.environ["FAKE_GH_STATE"])
args = sys.argv[1:]
with open(state / "calls.log", "a") as f:
    f.write(" ".join(args) + "\n")
rels = state / "releases"
rels.mkdir(exist_ok=True)
if args[:2] == ["auth", "status"]:
    sys.exit(int(os.environ.get("FAKE_GH_AUTH", "0")))
elif args[:2] == ["release", "view"]:
    sys.exit(0 if (rels / args[2]).is_dir() else 1)
elif args[:2] == ["release", "create"]:
    (rels / args[2]).mkdir()
elif args[:2] == ["release", "upload"]:
    assert "--clobber" in args
    files = [a for a in args[3:] if a.endswith((".zip", ".json"))]
    assert files
    for f in files:
        shutil.copy(f, rels / args[2])
elif args[:2] == ["release", "delete"]:
    assert "--cleanup-tag" in args and "--yes" in args
    shutil.rmtree(rels / args[2])
elif args[:3] == ["api", "-X", "POST"]:
    assert args[3] == "repos/o/r/pages/builds"
    sys.exit(int(os.environ.get("FAKE_PAGES_EXIT", "0")))
elif args[0] == "api":
    tags = sorted(p.name for p in rels.iterdir())
    if "--jq" in args:
        print("\n".join(tags))
    else:
        print(json.dumps([[{"tag_name": t, "draft": False, "assets": [
            {"name": a.name, "state": "uploaded", "size": a.stat().st_size,
             "created_at": "2026-12-23T09:11:26Z",
             "browser_download_url": a.as_uri()} for a in (rels / t).iterdir()]} for t in tags]]))
else:
    sys.exit("unexpected gh call: %r" % args)
'''

FAKE_BUILD = r'''#!/usr/bin/env bash
set -euo pipefail
echo "build $1 FORCE_DOWNLOAD=${FORCE_DOWNLOAD:-}" >> "$FAKE_GH_STATE/calls.log"
mkdir -p "$2/out"
cp "$FAKE_MAPS"/* "$2/out/"
exit "${FAKE_BUILD_EXIT:-0}"
'''


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True,
                          capture_output=True, text=True).stdout


def add_map(folder, region, last_modified=DEC, size=None):
    folder.mkdir(parents=True, exist_ok=True)
    base = region[0].upper() + region[1:] + "_moto"
    data = f"map {region} {last_modified}".encode()
    (folder / f"{base}.obf.zip").write_bytes(data)
    (folder / f"{base}.json").write_text(json.dumps({
        "region": region, "extract_last_modified": last_modified, "timestamp": 1796083200,
        "containerSize": len(data) if size is None else size, "contentSize": 99}))


class Env:
    def __init__(self, tmp):
        self.repo, self.origin = tmp / "repo", tmp / "origin.git"
        self.state, self.maps = tmp / "state", tmp / "maps"
        self.rels = self.state / "releases"
        for d in (self.repo / "scripts", self.repo / "maps", self.rels, self.maps, tmp / "bin"):
            d.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "--bare", str(self.origin)], check=True)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        git(self.repo, "remote", "add", "origin", str(self.origin))
        git(self.repo, "config", "user.name", "Owner")
        git(self.repo, "config", "user.email", "owner@example.org")
        for s in ("publish_maps.sh", "publish_local.sh", "make_index.py", "check_extract_changed.py"):
            shutil.copy(ROOT / "scripts" / s, self.repo / "scripts" / s)
        shutil.copy(ROOT / "maps/regions.json", self.repo / "maps")
        (self.repo / "scripts/build_region.sh").write_text(FAKE_BUILD)
        (self.repo / "scripts/build_region.sh").chmod(0o755)
        gh = tmp / "bin/gh"
        gh.write_text(f"#!{sys.executable}\n{FAKE_GH}")
        gh.chmod(0o755)
        self.env = {**os.environ, "PATH": f"{tmp / 'bin'}{os.pathsep}{os.environ['PATH']}",
                    "FAKE_GH_STATE": str(self.state), "FAKE_MAPS": str(self.maps),
                    "GITHUB_REPOSITORY": "o/r", "PYTHON": sys.executable, "MC_HOME": str(tmp),
                    "UPLOAD_RETRY_DELAY": "0"}
        for k in list(self.env):  # these tests may themselves run in Actions
            if k == "GITHUB_ACTIONS" or k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_")):
                del self.env[k]

    def run(self, script, *args, **env):
        return subprocess.run(["/bin/bash", str(self.repo / "scripts" / script), *map(str, args)],
                              env={**self.env, **env}, capture_output=True, text=True)

    def calls(self):
        log = self.state / "calls.log"
        return log.read_text().splitlines() if log.exists() else []

    def index(self):
        return json.loads(git(self.origin, "show", "gh-pages:maps.json"))


@pytest.fixture
def e(tmp_path):
    return Env(tmp_path)


def test_map_release_not_latest():
    found = 0
    for path in PUBLISHERS:
        text = re.sub(r"\\\n\s*", " ", path.read_text(encoding="utf-8"))
        for line in text.splitlines():
            if "gh release create" in line and not line.lstrip().startswith("#"):
                found += 1
                assert "--latest=false" in line, f"{path.name}: {line.strip()}"
    assert found >= 1


def test_publish_creates_release_index_and_orphan_branch(e):
    add_map(e.maps, "andorra_europe")
    r = e.run("publish_maps.sh", e.maps)
    assert r.returncode == 0, r.stderr
    assert {p.name for p in (e.rels / "maps-2026-12").iterdir()} == {
        "Andorra_europe_moto.obf.zip", "Andorra_europe_moto.json"}
    assert [i["filename"] for i in e.index()["items"]] == ["Andorra_europe_moto.obf.zip"]
    assert git(e.origin, "ls-tree", "--name-only", "gh-pages").split() == [".nojekyll", "maps.json"]


def test_subset_rerun_reuses_release_and_keeps_history_and_other_files(e):
    add_map(e.maps, "andorra_europe")
    add_map(e.maps, "portugal_europe")
    assert e.run("publish_maps.sh", e.maps).returncode == 0
    # Someone adds a file to gh-pages by hand: a publish must not drop it.
    git(e.repo, "fetch", "-q", "origin", "gh-pages")
    git(e.repo, "checkout", "-q", "-b", "pages", "FETCH_HEAD")
    (e.repo / "CNAME").write_text("x")
    git(e.repo, "add", "CNAME")
    git(e.repo, "-c", "user.name=t", "-c", "user.email=t@t",
        "-c", "commit.gpgsign=false", "commit", "-qm", "manual")
    git(e.repo, "push", "-q", "origin", "HEAD:gh-pages")
    for f in e.maps.glob("Portugal*"):
        f.unlink()
    r = e.run("publish_maps.sh", e.maps)
    assert r.returncode == 0, r.stderr
    assert sum(c.startswith("release create") for c in e.calls()) == 1
    assert len(e.index()["items"]) == 2
    assert "CNAME" in git(e.origin, "ls-tree", "--name-only", "gh-pages")
    assert git(e.origin, "rev-list", "--count", "gh-pages").strip() == "3"


def test_each_region_goes_to_the_month_of_its_extract(e):
    add_map(e.maps, "andorra_europe", DEC)
    add_map(e.maps, "portugal_europe", NOV)
    assert e.run("publish_maps.sh", e.maps).returncode == 0
    assert (e.rels / "maps-2026-12/Andorra_europe_moto.obf.zip").exists()
    assert (e.rels / "maps-2026-11/Portugal_europe_moto.obf.zip").exists()
    assert not (e.rels / "maps-2026-12/Portugal_europe_moto.obf.zip").exists()


def test_prune_keeps_two_newest_and_never_touches_versions(e):
    for tag in ("v0.1.0", "v1.0.0", "maps-2026-09", "maps-2026-10", "maps-2026-11"):
        (e.rels / tag).mkdir()
    add_map(e.maps, "andorra_europe")
    assert e.run("publish_maps.sh", e.maps).returncode == 0
    assert {p.name for p in e.rels.iterdir()} == {
        "v0.1.0", "v1.0.0", "maps-2026-11", "maps-2026-12"}


def test_no_prune_when_the_index_cannot_be_published(e):
    for tag in ("maps-2026-09", "maps-2026-10", "maps-2026-11"):
        (e.rels / tag).mkdir()
    add_map(e.maps, "andorra_europe")
    hook = e.origin / "hooks/pre-receive"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    assert e.run("publish_maps.sh", e.maps).returncode != 0
    assert not any(c.startswith("release delete") for c in e.calls())


def test_on_the_mac_uses_own_identity_and_requests_no_pages_build(e):
    add_map(e.maps, "andorra_europe")
    r = e.run("publish_maps.sh", e.maps)
    assert r.returncode == 0, r.stderr
    assert git(e.origin, "log", "--format=%an/%cn", "gh-pages").strip() == "Owner/Owner"
    assert not any("pages/builds" in c for c in e.calls())
    assert "::" not in r.stdout + r.stderr


@pytest.mark.parametrize("pages_exit", ["0", "1"])
def test_in_actions_uses_bot_and_requests_pages_build_before_pruning(e, pages_exit):
    for tag in ("maps-2026-10", "maps-2026-11"):
        (e.rels / tag).mkdir()
    add_map(e.maps, "andorra_europe")
    r = e.run("publish_maps.sh", e.maps, GITHUB_ACTIONS="true", FAKE_PAGES_EXIT=pages_exit)
    assert r.returncode == 0, r.stderr
    bot = "github-actions[bot]"
    assert git(e.origin, "log", "--format=%an/%cn", "gh-pages").strip() == f"{bot}/{bot}"
    calls = e.calls()
    build = calls.index("api -X POST repos/o/r/pages/builds")
    assert build < calls.index("release delete maps-2026-10 --repo o/r --cleanup-tag --yes")
    assert ("::warning::could not request a GitHub Pages build" in r.stdout) == (pages_exit == "1")


def workflow_step(name):
    text = (ROOT / ".github/workflows/maps.yml").read_text(encoding="utf-8")
    return re.search(rf"- name: {name}\n(.*?)(?=\n      - |\n  \w|\Z)", text, re.S).group(1)


def test_map_artifacts_outlive_a_late_rerun():
    assert int(re.search(r"retention-days: (\d+)", workflow_step("Upload map")).group(1)) >= 7


def test_publish_step_fails_without_maps(tmp_path):
    script = workflow_step("Publish").split("run: |\n", 1)[1]
    r = subprocess.run(["/bin/bash", "-eo", "pipefail", "-c", script], cwd=tmp_path,
                       capture_output=True, text=True)
    assert r.returncode == 1
    assert "::error::" in r.stdout


@pytest.mark.parametrize("case", ["empty", "size", "nozip"])
def test_bad_input_publishes_nothing(e, case):
    if case == "size":
        add_map(e.maps, "andorra_europe", size=1)
    elif case == "nozip":
        add_map(e.maps, "andorra_europe")
        (e.maps / "Andorra_europe_moto.obf.zip").unlink()
    r = e.run("publish_maps.sh", e.maps)
    assert r.returncode != 0 and "error:" in r.stderr
    assert not any(c.startswith("release") for c in e.calls())


def test_publish_local_builds_fresh_and_publishes(e):
    add_map(e.maps, "portugal_europe", NOV)
    r = e.run("publish_local.sh", "portugal_europe")
    assert r.returncode == 0, r.stderr
    assert "build portugal_europe FORCE_DOWNLOAD=1" in e.calls()
    assert (e.rels / "maps-2026-11/Portugal_europe_moto.obf.zip").exists()
    assert len(e.index()["items"]) == 1


@pytest.mark.parametrize("env", [{"FAKE_BUILD_EXIT": "1"}, {"MC_HOME": ""}, {"FAKE_GH_AUTH": "1"}])
def test_publish_local_refuses(e, env):
    add_map(e.maps, "portugal_europe")
    assert e.run("publish_local.sh", "portugal_europe", **env).returncode != 0
    assert not any(c.startswith("release") for c in e.calls())
