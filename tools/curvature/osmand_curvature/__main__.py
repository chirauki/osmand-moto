import argparse
import json
import sys
from pathlib import Path

from .tagger import tag_extract


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="osmand_curvature",
        description="Tag roads in an OSM extract with osmand_curvature (1-4).")
    ap.add_argument("src", type=Path, help="input extract (.osm.pbf or .osm)")
    ap.add_argument("dst", type=Path, help="output extract")
    ap.add_argument("--stats", type=Path, help="write statistics JSON here")
    ap.add_argument("--report-refs", type=Path,
                    help="write km per class per ref (trunk..tertiary) JSON here")
    args = ap.parse_args(argv)
    stats = tag_extract(args.src, args.dst, args.stats, args.report_refs)
    print(json.dumps({k: stats[k] for k in ("roads", "split_ways", "new_ways", "seconds")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
