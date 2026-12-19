#!/usr/bin/env python3
"""Agnes quality A/B test bandobast (19 Dec 2026 research).

Key milte hi chalao: 10 asal real-life prompt Cloudflare aur
Agnes dono se banao, side-by-side contact sheet + report.
Faisla Rishabh ka: Agnes photo asal lage tabhi backup pakka.
Card kabhi nahi; AGNES_API_KEY env/secret se hi aayegi.

Chalao (GitHub Actions ya laptop, keys env mein):
  python3 tools/agnes_ab_test.py --out output/agnes-ab
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__),
                                "..", "pipeline"))
import gen_images  # noqa: E402

PROMPTS = [
    "a young Indian man sitting alone at a tea stall in the "
    "evening, looking at his phone, sad mood",
    "an Indian woman in a saree standing at a bus stop in "
    "rain, holding an umbrella",
    "an old Indian farmer walking through a green field at "
    "sunrise with a stick",
    "a college student studying late night in a small room, "
    "table lamp light",
    "a mother serving food to her son in a simple Indian home "
    "kitchen",
    "a man repairing a motorcycle in a small roadside workshop",
    "a girl reading a letter near a window, soft daylight, "
    "emotional expression",
    "two friends laughing at a street food cart in Delhi",
    "a shopkeeper opening his small grocery shop in the morning",
    "a man walking alone on an empty road at dusk, long shadows",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="output/agnes-ab")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    report = []
    for i, prompt in enumerate(PROMPTS):
        scene = gen_images.scene_prompt(prompt)
        row = {"i": i, "prompt": prompt}
        for name, fn in (("cloudflare", gen_images.cloudflare),
                         ("agnes", gen_images.agnes)):
            try:
                data = fn(scene, seed=1000 + i)
                path = os.path.join(args.out, f"{i:02d}-{name}.jpg")
                with open(path, "wb") as fh:
                    fh.write(data)
                row[name] = {"ok": True, "file": path,
                             "bytes": len(data)}
            except Exception as exc:  # noqa: BLE001
                row[name] = {"ok": False,
                             "wajah": str(exc)[:300]}
        report.append(row)
        print(i, row["cloudflare"].get("ok"),
              row["agnes"].get("ok"), flush=True)
    with open(os.path.join(args.out, "report.json"), "w",
              encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    # Contact sheet: har prompt ki jodi side-by-side.
    try:
        from PIL import Image
        rows = []
        for i in range(len(PROMPTS)):
            pair = []
            for name in ("cloudflare", "agnes"):
                path = os.path.join(args.out, f"{i:02d}-{name}.jpg")
                if os.path.isfile(path):
                    im = Image.open(path).convert("RGB")
                    im.thumbnail((360, 640))
                    pair.append(im)
                else:
                    pair.append(Image.new("RGB", (360, 640),
                                          (40, 40, 40)))
            sheet_row = Image.new("RGB", (720, 640))
            sheet_row.paste(pair[0], (0, 0))
            sheet_row.paste(pair[1], (360, 0))
            rows.append(sheet_row)
        sheet = Image.new("RGB", (720, 640 * len(rows)))
        for i, r in enumerate(rows):
            sheet.paste(r, (0, 640 * i))
        sheet.save(os.path.join(args.out, "contact-sheet.jpg"),
                   quality=85)
        print("contact sheet:", os.path.join(
            args.out, "contact-sheet.jpg"))
    except Exception as exc:  # noqa: BLE001
        print("contact sheet nahi bani:", exc)
    print("Left = Cloudflare FLUX.2, Right = Agnes. "
          "Faisla Rishabh ka.")


if __name__ == "__main__":
    main()
