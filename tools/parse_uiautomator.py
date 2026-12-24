#!/usr/bin/env python3
"""Print visible text + bounds from an Android uiautomator dump."""
import re
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "ui.xml"
try:
    s = open(path, encoding="utf-8").read()
except Exception as e:
    print("cannot read", path, e)
    sys.exit(0)

found = False
for m in re.finditer(r'<node[^>]*>', s):
    node = m.group(0)
    tm = re.search(r'text="([^"]*)"', node)
    bm = re.search(r'bounds="([^"]*)"', node)
    cm = re.search(r'class="([^"]*)"', node)
    if tm and tm.group(1):
        found = True
        print("TEXT:", tm.group(1), bm.group(1) if bm else "", cm.group(1) if cm else "")
if not found:
    print("no text nodes in", path)
