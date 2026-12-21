#!/usr/bin/env python3
"""Write a rendering_types.xml that registers the osmand_curvature routing tag.

usage: make_rendering_types.py <mapcreator_lib_dir> <out.xml>

Extracts net/osmand/osm/rendering_types.xml from OsmAnd-java-*.jar and inserts
<routing_type tag="osmand_curvature" mode="amend"/> once inside <category name="routing">.
Text based on purpose: comments and formatting of the original stay intact.
"""
import re
import sys
import zipfile
from pathlib import Path

ENTRY = "net/osmand/osm/rendering_types.xml"
TAG = '<routing_type tag="osmand_curvature" mode="amend"/>'


class MissingRoutingCategory(Exception):
    pass


def insert_routing_type(xml):
    if TAG in xml:
        return xml
    m = re.search(r'<category\s+name="routing"\s*>', xml)
    if not m:
        raise MissingRoutingCategory('no <category name="routing"> in rendering_types.xml')
    end = xml.find("</category>", m.end())
    if end < 0:
        raise MissingRoutingCategory('<category name="routing"> is not closed')
    # indent like the closing tag's children: closing tag indent + one tab
    line_start = xml.rfind("\n", 0, end) + 1
    indent = xml[line_start:end]
    if indent.strip():
        indent = ""
    return xml[:line_start] + indent + "\t" + TAG + "\n" + xml[line_start:]


def main(argv):
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    lib, out = Path(argv[1]), Path(argv[2])
    jars = sorted(lib.glob("OsmAnd-java-*.jar"))
    if not jars:
        print(f"no OsmAnd-java-*.jar in {lib}", file=sys.stderr)
        return 1
    with zipfile.ZipFile(jars[0]) as z:
        xml = z.read(ENTRY).decode("utf-8")
    try:
        xml = insert_routing_type(xml)
    except MissingRoutingCategory as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    out.write_text(xml, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
