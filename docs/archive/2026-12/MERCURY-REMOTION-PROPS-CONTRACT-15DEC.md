# Mercury draft — Remotion props contract (15 Dec 2026)

Asal pipeline apply NAHI kiya (batch15 apply chal raha hai). Draft hai, saboot nahi.

## Gap (asal code se verify)
- `pipeline/remotion_render.py` `render()` sirf composition naam, props dict, secret-key, JSON 64KB jaanchta hai — composition-wise props shape bilkul nahi.
- `remotion/src/HookCard.tsx`: `channel.toUpperCase()` — channel missing/non-string par render crash; title/subtitle lambai seema nahi (96px par safe-zone overflow); accent koi bhi CSS value.
- `remotion/src/WordCaption.tsx`: `words.find(...)` — words array na ho toh crash; unsorted/overlap mein pehla jeet-ta hai; start>=end/negative/NaN shabd kabhi dikhta nahi; lamba shabd 104px overflow. `Root.tsx` calculateMetadata last word ko max maanta hai, words missing par crash.
- `remotion/src/BeforeAfter.tsx`: beforeSrc/afterSrc koi bhi URL — render par network fetch (offline niyam tootta hai); dono khaali hon toh rang wala khaali card "safal MP4" ban jata hai (nakli output); label seema nahi; `Img src` relative naam par `staticFile()` bhi nahi hai, public/ file asal mein milegi ya nahi NOT VERIFIED.
- TSX test nahi, `remotion/node_modules` nahi (npm install haath se, khud kabhi nahi).

## Mercury rounds (low, ek-ek call)
- Round 1 (19,845 token): chook — words field `text` invent (asal `word`), BeforeAfter `label` invent (asal beforeLabel/afterLabel), WordCaption/BeforeAfter accent jaanch chooti, Root 1920x1080 landscape + `RemotionRoot` naam (index.ts `Root` import karta hai), defaultProps gayab, WordCaption frame ko second maana, BeforeAfter wipe hata side-by-side, test import `pipeline.remotion_render` galat.
- Corrected round (26,603 token): field/akar sudhre, par chook — `src/components/` path invent (asal `src/`), TSX runtime guard phir bhi gayab (`title.length`/`words.find` crash barkarar), design drift, aur poori `remotion_render.py` replacement asal hardened render (secret scrub, atomic MP4, status/env/timeout/symlink jaanch, dry_run shape) tod deti; BeforeAfter default src `before.jpg` invent — khaali props nakli card phir bhi pass.
- Final neeche Muse splice hai: Mercury ka validation dhaancha, asal file mein additive patch, BeforeAfter src par koi default nahi.

## Python patch (remotion_render.py mein additive)
`render()` mein props dict jaanch ke turant baad ek line: `props = validate_props(composition, props)` — baaki hardened code barkarar. Neeche wala block `render` se pehle jodo:

```python
# --- composition-wise props contract (draft splice) ---
import math as _math
_HEX6 = re.compile(r"^#[0-9a-fA-F]{6}$")
_SRC_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*(/[A-Za-z0-9][A-Za-z0-9._-]*)*\.(jpg|jpeg|png|webp)$", re.I)
_DEFAULTS = {
    "HookCard": {"title": "Hook yahan likho", "subtitle": "", "channel": "SnapBakchod", "accent": "#f5c518"},
    "WordCaption": {"words": [{"word": "ek", "start": 0, "end": 0.6}, {"word": "shabd", "start": 0.6, "end": 1.2}], "accent": "#f5c518"},
    "BeforeAfter": {"beforeLabel": "BEFORE", "afterLabel": "AFTER", "accent": "#f5c518"},
}
def _pstr(p, k, comp, maxlen, allow_empty=False):
    v = p[k]
    if not isinstance(v, str) or any(ord(c) < 32 or ord(c) == 127 for c in v):
        raise ValueError(f"[{comp}] {k} saaf string hona chahiye")
    if not allow_empty and not v.strip():
        raise ValueError(f"[{comp}] {k} khaali nahi ho sakta")
    if len(v) > maxlen:
        raise ValueError(f"[{comp}] {k} {maxlen} akshar se bada hai")
def _paccent(p, comp):
    if not isinstance(p["accent"], str) or not _HEX6.match(p["accent"]):
        raise ValueError(f"[{comp}] accent #RRGGBB hex hona chahiye")
def validate_props(composition, props):
    """Merged props lautata hai; galat par ValueError. BeforeAfter src
    par default NAHI — khaali card nakli output hoga."""
    if composition not in _DEFAULTS:
        raise ValueError(f"composition {composition!r} nahi hai")
    if props is None:
        props = {}
    if not isinstance(props, dict):
        raise ValueError("props must be a dict or None")
    known = set(_DEFAULTS[composition]) | ({"beforeSrc", "afterSrc"} if composition == "BeforeAfter" else set())
    unknown = set(props) - known
    if unknown:
        raise ValueError(f"[{composition}] unknown prop(s): {sorted(map(str, unknown))}")
    p = dict(_DEFAULTS[composition]); p.update(props)
    _paccent(p, composition)
    if composition == "HookCard":
        _pstr(p, "title", composition, 60); _pstr(p, "subtitle", composition, 140, True); _pstr(p, "channel", composition, 40)
    elif composition == "WordCaption":
        words = p["words"]
        if not isinstance(words, list) or not words or len(words) > 400:
            raise ValueError("[WordCaption] words 1..400 ki list honi chahiye")
        prev = 0.0
        for i, w in enumerate(words):
            if not isinstance(w, dict) or set(w) != {"word", "start", "end"}:
                raise ValueError(f"[WordCaption] words[{i}] mein sirf word/start/end hon")
            _pstr(w, "word", composition, 30)
            s, e = w["start"], w["end"]
            if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not _math.isfinite(x) for x in (s, e)):
                raise ValueError(f"[WordCaption] words[{i}] start/end finite number hon")
            if s < prev or e <= s or e - s > 10:
                raise ValueError(f"[WordCaption] words[{i}] sorted, overlap-free, 0<duration<=10s ho")
            prev = e
        if prev > 120:
            raise ValueError("[WordCaption] kul duration 120s se bada hai")
    else:
        _pstr(p, "beforeLabel", composition, 24); _pstr(p, "afterLabel", composition, 24)
        for k in ("beforeSrc", "afterSrc"):
            v = p.get(k)
            if not isinstance(v, str) or not _SRC_OK.match(v) or ".." in v.split("/"):
                raise ValueError(f"[BeforeAfter] {k} public/ ke andar ka relative jpg/png/webp naam ho; URL/absolute/traversal band")
    return p
```

## TSX raksha (design barkarar, sirf guard)
- HookCard: props unknown lo; `str()` fallback (title "Hook yahan likho", channel "SnapBakchod"), accent `^#[0-9a-fA-F]{6}$` warna "#f5c518"; title lambai par font 96/76/60 shrink + wordBreak. Spring/fade/padding/rang asal wale.
- WordCaption: words Array.isArray jaanch, har item word/start/end finite + end>start filter, sort + overlap drop, accent hex fallback, shabd lambai par font 104/80/60 shrink. t = frame/fps barkarar, padding 520px barkarar.
- BeforeAfter: src wahi regex jaanch (relative jpg/png/webp, URL/traversal band); galat/khaali src par laal error frame (nakli card nahi); sahi src par `Img src={staticFile(src)}`; wipe clipPath 75-105 aur label design barkarar, label 24 akshar par kaato.
- Root: export `Root`, 1080x1920, defaultProps asal wale; calculateMetadata words guard + max end + 0.5s, kam se kam 2s.

## Test (offline, asal run)
Probe /tmp copy par splice karke chalaya, socket guard network-zero: **23/23 PASS** — sahi props dry_run tak, har galat case (channel number, lamba title, accent naam, unknown key, text field, overlap, unsorted, NaN, khaali words, src gayab/remote/protocol-relative/data/traversal/backslash/absolute/galata ext, lamba label) ValueError. Probe code:

```python
import socket, sys
socket.socket = lambda *a, **k: (_ for _ in ()).throw(AssertionError("network band"))
sys.path.insert(0, "/tmp/remoprobe")
import remotion_render as rr
ok = bad = 0
def good(name, comp, props):
    global ok, bad
    try:
        r = rr.render(comp, props, "/tmp/x.mp4", env={})
        assert r.get("dry_run") is True, r; ok += 1; print("PASS", name)
    except Exception as e:
        bad += 1; print("FAIL", name, type(e).__name__, e)
def rejects(name, comp, props):
    global ok, bad
    try:
        rr.render(comp, props, "/tmp/x.mp4", env={}); bad += 1; print("FAIL", name, "ValueError nahi aaya")
    except ValueError:
        ok += 1; print("PASS", name)
good("hook defaults", "HookCard", None)
good("hook sahi", "HookCard", {"title": "Sach", "channel": "RamTech", "accent": "#35d0ba"})
good("caption sahi", "WordCaption", {"words": [{"word": "ek", "start": 0, "end": 0.5}, {"word": "do", "start": 0.5, "end": 1}]})
good("beforeafter sahi", "BeforeAfter", {"beforeSrc": "img/before.jpg", "afterSrc": "after.PNG"})
rejects("hook channel number", "HookCard", {"channel": 5})
rejects("hook title lamba", "HookCard", {"title": "x" * 61})
rejects("hook accent naam", "HookCard", {"accent": "red"})
rejects("hook unknown key", "HookCard", {"titel": "typo"})
rejects("caption text field", "WordCaption", {"words": [{"text": "ek", "start": 0, "end": 1}]})
rejects("caption overlap", "WordCaption", {"words": [{"word": "a", "start": 0, "end": 1}, {"word": "b", "start": 0.5, "end": 1.5}]})
rejects("caption unsorted", "WordCaption", {"words": [{"word": "a", "start": 2, "end": 3}, {"word": "b", "start": 0, "end": 1}]})
rejects("caption NaN", "WordCaption", {"words": [{"word": "a", "start": float("nan"), "end": 1}]})
rejects("caption khaali", "WordCaption", {"words": []})
rejects("caption accent galat", "WordCaption", {"accent": "#fff"})
rejects("ba src gayab nakli card", "BeforeAfter", {})
rejects("ba remote url", "BeforeAfter", {"beforeSrc": "https://x.example/a.jpg", "afterSrc": "b.jpg"})
rejects("ba protocol-relative", "BeforeAfter", {"beforeSrc": "//x.example/a.jpg", "afterSrc": "b.jpg"})
rejects("ba data uri", "BeforeAfter", {"beforeSrc": "data:image/png;base64,AAAA", "afterSrc": "b.jpg"})
rejects("ba traversal", "BeforeAfter", {"beforeSrc": "../secret.jpg", "afterSrc": "b.jpg"})
rejects("ba backslash", "BeforeAfter", {"beforeSrc": "img\\a.jpg", "afterSrc": "b.jpg"})
rejects("ba absolute", "BeforeAfter", {"beforeSrc": "/etc/a.jpg", "afterSrc": "b.jpg"})
rejects("ba galat ext", "BeforeAfter", {"beforeSrc": "a.gif", "afterSrc": "b.jpg"})
rejects("ba label lamba", "BeforeAfter", {"beforeSrc": "a.jpg", "afterSrc": "b.jpg", "beforeLabel": "x" * 25})
print(f"PROBE {ok}/{ok+bad} PASS")
sys.exit(1 if bad else 0)
```

## Apply-ready
Haan draft ke roop mein, sharton ke saath: batch15 ke baad asal `remotion_render.py` dobara padh kar patch + TSX guard splice, Python suite + JS suite, phir node_modules haath se install ke baad ek asal render jaanch (HookCard/WordCaption/BeforeAfter teeno, staticFile path saboot ke saath). NOT VERIFIED: asal render, TSX compile (typescript uplabdh nahi tha), staticFile vyavhaar, font shrink ka asal overflow saboot.
Rollback: patch block + ek call line hatao, TSX guard hatao — props phir bina jaanch ke jayenge, isliye rollback sirf render band karke.

## Agla gap
Batch15 ke baad iska apply lane, ya agla untouched gap. Kuch post/deploy/push/network/secrets/migration nahi, posting taale band.
