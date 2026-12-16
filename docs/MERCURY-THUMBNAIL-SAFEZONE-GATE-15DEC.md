# Mercury draft — thumbnail safe-zone gate (15 Dec 2026)

Draft hai, asal pipeline apply **nahi** kiya (push ka intezaar hai).
Final code Mercury dhaanche par Muse splice hai, doc mein saaf likha hai.

## Gap (asal code se verify)

1. `pipeline/thumbnail_engine.py` `render_thumbnail` mein:
   `if not check_box(title_box, "thumb"):` — `check_box` dict
   `{"ok": bool, "violations": [...]}` deta hai, dict hamesha truthy,
   gate kabhi fire nahi hota.
2. Badge box `(60,56,badge_w,60)` aur CTA text `(62,620)` font 42
   kabhi safe-zone check nahi hote. `_validated_brand` name 80 / CTA
   160 akshar tak deta hai. Probe (asal code): `name='X'*80`,
   `cta='Y '*80` par render safal, `safe_zone ok True`, jabki text
   canvas 1280x720 aur duration_badge zone (1080,620,200,100) se
   bahar jaata hai.
3. `title_box=(60,170,800,...)` hardcoded chaudaai, asal `widest`
   text width se nahi banta.

## Mercury rounds (low, max 65536, ek samay par ek call)

- Round 1 (24,719 token): dhaancha sahi (ValueError chuna, font
  shrink nahi), par chook — box `(x1,y1,x2,y2)` bana diya jabki
  format `(x,y,w,h)` hai, `textbbox` xyxy bina badle, test mein
  `pipeline.` import + invent `Brand` class, `draw/title_lines/
  line_height/title_font` invent naam, return dict baaki keys gayab.
- Corrected round (8,886 token) **reject** — gate ab bhi mara
  (`if not check_box(...)` waisa hi), badge/CTA jaanch gayab,
  title height galat, test pytest + invent module + `check_box`
  ko True/False mock. Scope regression.

## Final splice (Muse, Mercury dhaanche par)

`thumbnail_engine.py` mein teen badlaav:

1. Import: `from safe_zones import check_box, check_layout, ZONES_THUMB`
2. `title_box = (62, 170, max(1, widest), max(1, y - 170))`
3. Contrast gates ke baad, save se pehle:

```python
    badge_box = (60, 56, badge_w, 60)
    cta_w = d.textlength(b["cta"], font=cta_font)
    cta_box = (62, 620, max(1, cta_w), 50)
    try:
        layout = check_layout({"title": title_box, "badge": badge_box,
                               "cta": cta_box}, "thumb")
    except ValueError as exc:
        raise ValueError(f"thumbnail safe-zone box invalid: {exc}") from exc
    if layout["ok"] is not True:
        bad = {n: r["violations"] for n, r in layout["elements"].items()
               if r["ok"] is not True}
        raise ValueError(f"thumbnail safe-zone violations: {bad}")
```

   Return mein `"safe_zone": layout` (teeno element result),
   baaki keys barkarar.

Vyavhaar: overflow par saaf `ValueError`, font shrink nahi —
caller ko pata chale ki name/CTA chhota karna hai, chup-chaap
kati hui thumbnail kabhi nahi.

## Test (offline, asal run)

`/tmp` copy par splice, `py_compile` OK, socket guard network-zero,
probe **6/6 PASS**: normal ok (safe_zone teeno element), variant B
ok, lamba name raise + file nahi bani, lamba CTA raise + file nahi,
CTA duration-badge takraav raise, lamba title raise.

## Apply-ready

Haan, draft ke roop mein — shart: push ke baad asal
`thumbnail_engine.py` dobara padh kar splice + poori suite.
Seema: CTA box height 50 fixed hai (font 42 ka andaaza); asal
brand name/CTA chhote hain isliye normal render par asar nahi,
par apply par teeno channel ka asal thumbnail render jaanchna hoga.
`ab_variants` isi `render_thumbnail` ko bulata hai, alag patch
nahi chahiye — NOT VERIFIED apply samay confirm karna.

## Agla gap

Iska apply lane push ke baad, ya agla untouched gap.
Kuch post/deploy/push/network/secrets/migration nahi hua,
posting taale band hain.
