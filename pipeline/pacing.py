"""#22 Visual pacing / anti-repetition naap — 'lagta hai dheema hai' nahi,
number se faisla.

Shot list [{start,end,visual,words}] par naap:
- cuts/10s, avg shot, sabse lamba static hold
- pehle 3 second mein visual badla ya nahi (hook pakad)
- ek hi visual/hash kitni baar, lagataar do shot kitne milte-julte
- caption shabdon ki raftaar (shabd/second)
Tasveeron ke liye average-hash similarity (Pillow) — wahi photo
baar-baar wali galti pakadne ke liye.
"""

def average_hash(image_path, size=8):
    from PIL import Image
    img = Image.open(image_path).convert("L").resize((size, size))
    px = list(img.getdata())
    avg = sum(px) / len(px)
    bits = 0
    for p in px:
        bits = (bits << 1) | (1 if p >= avg else 0)
    return bits

def hash_similarity(a, b, size=8):
    """1.0 = bilkul ek jaisi, 0 = poori alag."""
    diff = bin(a ^ b).count("1")
    return 1 - diff / (size * size)

def analyze_pacing(shots, duration=None):
    """shots: [{start,end,visual,words?}] -> score 0-100 + warnings."""
    if not shots:
        return {"ok": False, "score": 0, "warnings": ["shot list khaali hai"]}
    shots = sorted(shots, key=lambda s: s["start"])
    dur = duration or max(s["end"] for s in shots)
    lengths = [max(0.0, s["end"] - s["start"]) for s in shots]
    cuts_per_10s = (len(shots) - 1) / dur * 10 if dur else 0
    max_hold = max(lengths)
    hook_change = any(s["start"] <= 3 < s["end"] or (0 < s["start"] <= 3)
                      for s in shots[1:]) or len(shots) > 1 and shots[1]["start"] <= 3
    visuals = [str(s.get("visual", "")) for s in shots]
    repeats = {v: visuals.count(v) for v in set(visuals) if v and visuals.count(v) > 1}
    consecutive_same = sum(1 for a, b in zip(visuals, visuals[1:]) if a and a == b)
    words = sum(s.get("words", 0) for s in shots)
    wps = words / dur if dur else 0
    warnings, score = [], 100
    if max_hold > 6:
        warnings.append(f"ek shot {max_hold:.1f}s ruka hai (>6s) — cut/zoom badlo"); score -= 20
    if cuts_per_10s < 1.5 and dur > 15:
        warnings.append(f"pacing dheema: {cuts_per_10s:.1f} cut/10s (target >=1.5)"); score -= 15
    if not hook_change:
        warnings.append("pehle 3 second mein visual nahi badla — hook kamzor"); score -= 20
    if repeats:
        warnings.append(f"wahi visual repeat: {repeats} — naya andaaz lao"); score -= 15 * len(repeats)
    if consecutive_same:
        warnings.append(f"{consecutive_same} baar lagataar ek hi visual"); score -= 10 * consecutive_same
    if wps > 3.2:
        warnings.append(f"caption tez: {wps:.1f} shabd/s — padhna mushkil"); score -= 10
    if 0 < wps < 1.2 and dur > 15:
        warnings.append(f"caption dheema: {wps:.1f} shabd/s"); score -= 5
    score = max(0, score)
    return {"ok": score >= 70 and not repeats, "score": score,
            "duration": dur, "shots": len(shots),
            "cuts_per_10s": round(cuts_per_10s, 2),
            "avg_shot_s": round(sum(lengths) / len(lengths), 2),
            "max_hold_s": round(max_hold, 2), "hook_change_3s": bool(hook_change),
            "repeated_visuals": repeats, "consecutive_same": consecutive_same,
            "words_per_s": round(wps, 2), "warnings": warnings}

def check_image_repetition(image_paths, threshold=0.92):
    """Tasveer jodiyon mein zyada milti-julti (wahi photo) pakdo."""
    hashes = [(p, average_hash(p)) for p in image_paths]
    pairs = []
    for i in range(len(hashes)):
        for j in range(i + 1, len(hashes)):
            sim = hash_similarity(hashes[i][1], hashes[j][1])
            if sim >= threshold:
                pairs.append({"a": hashes[i][0], "b": hashes[j][0],
                              "similarity": round(sim, 3)})
    return {"ok": not pairs, "near_duplicates": pairs}
