#!/usr/bin/env python3
"""Render both watchface Lua files from the shared template.

Usage:
  python3 watchface-common/render_lua.py          # write both watchface.lua files
  python3 watchface-common/render_lua.py --check  # fail if committed files differ
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = Path(__file__).resolve().parent / "watchface.lua.in"

THEMES = {
    "watchface-firefly/watchface.lua": {
        "HEADER_COMMENT": "\n".join(
            [
                "-- 流萤「春日手信」watchface for Xiaomi Smart Band 9 Pro (n67, 336x480)",
                "-- Wake fade follows jeremisty99/miband9pro-brightness-fade (AOD x0.62 + START_OPA=97,",
                "-- 13 frames x 15ms ~195ms). Bottom-right calories/steps use native Sec[9] jumps.",
            ]
        ),
        "BG_COLOR": "0xF6EEE8",
        "DATE_COLOR": "0x3E5C54",
        "TIME_COLOR": "0x1B2E2A",
        "SEC_COLOR": "0xBE8A34",
        "VAL_COLOR": "0x1B2E2A",
        "GLOBAL_NAME": "vela_firefly",
    },
    "watchface-schale/watchface.lua": {
        "HEADER_COMMENT": "\n".join(
            [
                "-- 白子 SCHALE watchface for Xiaomi Smart Band 9 Pro (n67, 336x480)",
                "-- Two selectable styles (黑袜 / 白袜) share this same Lua layout.",
                "-- Wake fade follows jeremisty99/miband9pro-brightness-fade (AOD x0.62 + START_OPA=97,",
                "-- 13 frames x 15ms ~195ms). Bottom-right calories/steps use native Sec[9] jumps.",
            ]
        ),
        "BG_COLOR": "0xEAF2FB",
        "DATE_COLOR": "0x34486E",
        "TIME_COLOR": "0x17233F",
        "SEC_COLOR": "0xB8862F",
        "VAL_COLOR": "0x17233F",
        "GLOBAL_NAME": "vela_schale",
    },
}


def render(theme: dict[str, str]) -> str:
    text = TEMPLATE.read_text(encoding="utf-8")
    for key, value in theme.items():
        text = text.replace("{{" + key + "}}", value)
    if "{{" in text or "}}" in text:
        raise ValueError("unresolved placeholder in rendered Lua")
    return text


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="only verify committed files match template")
    args = parser.parse_args()

    stale: list[str] = []
    for rel, theme in THEMES.items():
        target = ROOT / rel
        expected = render(theme)
        if args.check:
            actual = target.read_text(encoding="utf-8") if target.is_file() else None
            if actual != expected:
                stale.append(rel)
        else:
            target.write_text(expected, encoding="utf-8")
            print(f"wrote {rel} ({len(expected.encode('utf-8'))} bytes)")

    if stale:
        print("out of sync with watchface-common/watchface.lua.in:", file=sys.stderr)
        for rel in stale:
            print(f"  {rel}", file=sys.stderr)
        return 1
    if args.check:
        print("Lua template sync OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
