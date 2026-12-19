#!/usr/bin/env python3
"""Agnes-only quality test (19 Dec 2026): 10 photo, Cloudflare quota zero kharch.
tools/agnes_ab_test.py Cloudflare bhi chalata hai -- ye wala sirf Agnes.
Chalao jahan AGNES_API_KEY env mein ho (GitHub Actions secret):
  python3 tools/agnes_only_test.py --out output/agnes-only
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__),
                                "..", "pipeline"))
import gen_images  # noqa: E402
from agnes_ab_test import PROMPTS  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="output/agnes-only")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    report = []
    for i, prompt in enumerate(PROMPTS):
        scene = gen_images.scene_prompt(prompt)
        row = {"i": i, "prompt": prompt}
        try:
            data = gen_images.agnes(scene, seed=1000 + i)
            path = os.path.join(args.out, f"{i:02d}-agnes.jpg")
            with open(path, "wb") as fh:
                fh.write(data)
            row["agnes"] = {"ok": True, "file": path,
                            "bytes": len(data)}
        except Exception as exc:  # noqa: BLE001
            row["agnes"] = {"ok": False, "wajah": str(exc)[:300]}
        report.append(row)
        print(i, row["agnes"].get("ok"), flush=True)
    with open(os.path.join(args.out, "report.json"), "w",
              encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    ok = sum(1 for r in report if r["agnes"].get("ok"))
    print(f"Agnes photo bani: {ok}/10. Faisla Rishabh ka.")


if __name__ == "__main__":
    main()
