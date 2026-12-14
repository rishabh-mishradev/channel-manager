"""#12 Brand Bible — alag saaf JSON (brand_bible.json) ka loader/validator.

Ek hi sach teeno channel ke liye; prompt/growth/comment/thumbnail sab
yahi padhen, apni-apni copy na rakhen (duplicate sach = drift).
"""
import json, os

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brand_bible.json")
REQUIRED = ("name", "tone", "visual", "cta", "forbidden", "colors", "formats")
CHANNELS = ("snap", "ramtech", "editing")

def load_bible(path=None):
    with open(path or _PATH, encoding="utf-8") as f:
        bible = json.load(f)
    errors = validate_bible(bible)
    if errors:
        raise ValueError("brand_bible.json galat: " + "; ".join(errors))
    return bible

def validate_bible(bible):
    errors = []
    chans = (bible or {}).get("channels") or {}
    for ch in CHANNELS:
        if ch not in chans:
            errors.append(f"{ch} channel gayab")
            continue
        for k in REQUIRED:
            if not chans[ch].get(k):
                errors.append(f"{ch}.{k} khaali")
        ratio = chans[ch].get("human_target_ratio")
        if ratio is not None and not (0 <= ratio <= 1):
            errors.append(f"{ch}.human_target_ratio 0-1 ke bahar")
    # Format niyam bible mein bhi pakke rahen
    if "painting" not in " ".join(chans.get("ramtech", {}).get("forbidden", [])).lower() \
            and "painting" not in chans.get("ramtech", {}).get("visual", "").lower():
        errors.append("ramtech painting-BAN niyam gayab")
    # Rishabh pakka: Snap har photo ekdum real-life, painting/anime/
    # cartoon BAN — bible se ye niyam hate toh load hi fail ho.
    snap = chans.get("snap", {})
    snap_text = (snap.get("visual", "") + " " +
                 " ".join(snap.get("forbidden", []))).lower()
    if "real-life" not in snap_text:
        errors.append("snap real-life photo niyam gayab")
    for banned in ("painting", "anime", "cartoon"):
        if banned not in snap_text:
            errors.append(f"snap {banned}-BAN niyam gayab")
    return errors

def channel_brand(channel, bible=None):
    bible = bible or load_bible()
    if channel not in bible["channels"]:
        raise ValueError(f"channel galat: {channel} (chalega: {', '.join(CHANNELS)})")
    return bible["channels"][channel]

if __name__ == "__main__":
    b = load_bible()
    print(json.dumps({k: v["name"] for k, v in b["channels"].items()},
                     ensure_ascii=False, indent=2))
