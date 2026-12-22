import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGIONS = json.loads((ROOT / "maps" / "regions.json").read_text(encoding="utf-8"))

SPAIN = ["andalusia", "aragon", "asturias", "baleares", "basque-country", "canarias",
         "cantabria", "castilla-la-mancha", "castilla-leon", "catalunya", "ceuta",
         "extremadura", "galicia", "madrid", "melilla", "murcia", "navarra", "rioja", "valencia"]
FRANCE = ["france_new-aquitaine_pyrenees-atlantiques_europe",
          "france_occitania_hautes-pyrenees_europe",
          "france_occitania_haute-garonne_europe",
          "france_occitania_ariege_europe",
          "france_occitania_pyrenees-orientales_europe"]
EXPECTED = {f"spain_{x}_europe" for x in SPAIN} | set(FRANCE) | {
    "portugal_europe", "andorra_europe", "italy_sardegna_europe"}


def km(a, b, c, d):
    p = math.pi / 180
    h = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def test_regions_file():
    assert len(REGIONS) == 27
    ids = [r["id"] for r in REGIONS]
    assert len(set(ids)) == 27
    assert set(ids) == EXPECTED
    for r in REGIONS:
        assert r["name"][""]
        assert r["runner"] in {"github", "local"}
        s = r["smoke"]
        assert len(s) == 4 and all(isinstance(v, (int, float)) for v in s)
        assert -90 <= s[0] <= 90 and -90 <= s[2] <= 90
        assert -180 <= s[1] <= 180 and -180 <= s[3] <= 180


def test_smoke_distance():
    # Default is 20 km; tiny regions must say so explicitly with smoke_min_km.
    for r in REGIONS:
        d = km(*r["smoke"])
        assert d >= r.get("smoke_min_km", 20), (r["id"], d)
    overrides = {r["id"] for r in REGIONS if "smoke_min_km" in r}
    assert overrides <= {"spain_ceuta_europe", "spain_melilla_europe"}


def test_smoke_pairs_stay_within_router_limit():
    # A pair over 270 km exceeded the router's 2048 MB limit with moto_curvy (Portugal, Lisboa-Porto).
    for r in REGIONS:
        assert km(*r["smoke"]) <= 180, (r["id"], km(*r["smoke"]))


def test_split_config():
    split = {r["id"]: r["split"] for r in REGIONS if "split" in r}
    assert set(split) == {"portugal_europe"}
    for s in split.values():
        assert re.fullmatch(r"\d+", s["admin_level"])
        assert len(s["parts"]) >= 2
        assert all(re.fullmatch(r"[a-z]+", p) for p in s["parts"])   # used in paths and job names
        names = [n for part in s["parts"].values() for n in part]
        assert len(names) == len(set(names))
    assert sum(map(len, split["portugal_europe"]["parts"].values())) == 18   # mainland districts


def test_portugal_smoke_route_crosses_the_cut():
    # Coimbra (south) to Aveiro (north): the validation of the merged map covers the seam.
    pt = next(r for r in REGIONS if r["id"] == "portugal_europe")
    assert pt["smoke"] == [40.2056, -8.4196, 40.6405, -8.6538]
    assert "Coimbra" in pt["split"]["parts"]["south"] and "Aveiro" in pt["split"]["parts"]["north"]


def test_java_heap_format():
    for r in REGIONS:
        if "java_heap" in r:
            assert re.fullmatch(r"\d+g", r["java_heap"]), r["id"]


def _heap_reported(region, env_heap, tmp_path):
    """Run build_region.sh up to the download, which fails on a fake curl; return the reported heap line."""
    import os
    import subprocess
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    curl = bindir / "curl"
    curl.write_text("#!/bin/sh\nexit 22\n")
    curl.chmod(0o755)
    mc = tmp_path / "mc"
    mc.mkdir(exist_ok=True)
    (mc / "utilities.sh").write_text("")
    env = {k: v for k, v in os.environ.items() if k != "JAVA_HEAP"}
    env.update(PATH=f"{bindir}:{env['PATH']}", MC_HOME=str(mc))
    if env_heap:
        env["JAVA_HEAP"] = env_heap
    p = subprocess.run(["bash", str(ROOT / "scripts" / "build_region.sh"), region, str(tmp_path / "work")],
                       env=env, capture_output=True, text=True)
    assert p.returncode != 0   # the fake download fails
    line = [ln for ln in (p.stdout + p.stderr).splitlines() if "java heap" in ln]
    assert line, p.stdout + p.stderr
    return line[0]


def test_heap_selection(tmp_path):
    assert _heap_reported("andorra_europe", None, tmp_path).endswith("java heap 10g")
    assert _heap_reported("andorra_europe", "7g", tmp_path).endswith("java heap 7g")
