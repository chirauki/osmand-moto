import json
import math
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
