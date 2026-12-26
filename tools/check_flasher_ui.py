#!/usr/bin/env python3
"""Verify the Android firmware flasher self-test result in a uiautomator XML dump."""
import re
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "ui_flasher.xml"
try:
    s = open(path, encoding="utf-8", errors="replace").read()
except Exception as e:
    print("flasher self-test: FAIL (cannot read", path, ":", e, ")")
    sys.exit(1)

has_pass = "自测通过" in s
has_check = "自检通过" in s
has_fail = "自测失败" in s
ok = has_pass and has_check and not has_fail
print("flasher self-test:", "PASS" if ok else "FAIL")
for m in re.findall(r"自测通过[^<\"]*", s)[:2]:
    print(" ", m)
if not ok:
    print(
        "  detail: self_test_text=", has_pass,
        "image_check_text=", has_check,
        "failure_text=", has_fail,
    )
    sys.exit(1)
