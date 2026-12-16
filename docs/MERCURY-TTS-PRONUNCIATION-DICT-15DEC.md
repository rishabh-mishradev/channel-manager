# MERCURY TTS-PRONUNCIATION-DICT — 15 Dec 2026 draft (apply nahi hua)

> CHETAAVNI: Ye Mercury draft hai, asal code mein apply NAHI. Apply lane asal code se milakar, invented hissa reject karke, test chalakar hi jode. Posting taale band.

# Draft: TTS Pronunciation Dictionary (SHAYARI_SPOKEN) — Gap Closure

---

## 1) Gap Saboot (file:line)

| File:Line | Kya likha hai | Kya missing hai |
|---|---|---|
| `pipeline/reel_factory.py:31` | Docstring: *"bolne ke liye alag Devanagari roop (SHAYARI_SPOKEN) sirf pronunciation ke liye hai, screen text kabhi nahi badalta"* | `SHAYARI_SPOKEN` dict code mein exist nahi karta |
| `pipeline/reel_factory.py:39-40` | `SHAYARI = ["Mohabbat ka khy kasur tha jalim", "Galtiya toh humse hui thi", ...` | `SHAYARI_SPOKEN` ka koi companion definition nahi |
| (gap description se) | `needs-pronunciation-review` gate exist karta hai | Respell/phoneme grep zero hai — gate ke paas check karne ka data hi nahi |

**Conclusion:** Docstring ne `SHAYARI_SPOKEN` ka promise kiya, par implementation kabhi likhi nahi gayi. Gate fail-closed hai par empty-set pe fail hota hai — har line ko flag karta hai, kuch resolve nahi karta.

---

## 2) Design

**Core principle:** Screen text = Roman script, kabhi change nahi hota. TTS input = Devanagari respelling, sirf awaaz ke liye.

```
SHAYARI (screen, Roman) ──► SHAYARI_SPOKEN (dict lookup) ──► Edge TTS
                                  │
                                  └─ miss → needs-pronunciation-review (fail-closed)
```

**Rules:**
1. `SHAYARI_SPOKEN` ek dict hai: `screen_text -> spoken_devanagari`
2. Har `SHAYARI` line ka entry hona **compulsory** hai — missing = gate fail = `preview-ready` kabhi nahi
3. Respelling sirf awaaz ke liye — screen rendering `SHAYARI` se hota hai, `SHAYARI_SPOKEN` se nahi
4. Edge TTS params unchanged: `hi-IN-Swara`, `rate -8%`, soft polite
5. Free/no-card: Edge TTS free hai, koi external pronunciation API nahi chahiye

---

## 3) Code Patch Proposal

`pipeline/reel_factory.py` — `SHAYARI` list ke turant baad (line ~40):

```python
# ── SHAYARI_SPOKEN: TTS pronunciation respelling (screen text kabhi nahi badalta) ──
# Screen text Roman hai; Edge TTS ko Devanagari chahiye sahi ucharan ke liye.
# Har SHAYARI line ka yahan entry hona compulsory hai — missing = gate fail.
SHAYARI_SPOKEN: dict[str, str] = {
    "Mohabbat ka khy kasur tha jalim": "मोहब्बत का ख़्याल क़सूर था ज़ालिम",
    "Galtiya toh humse hui thi": "ग़लतियाँ तो हमसे हुई थीं",
    # ... baaki lines ka respelling yahan
}

def spoken_for_screen(screen_text: str) -> str | None:
    """Screen text → spoken Devanagari. None = entry missing (fail-closed)."""
    if not isinstance(screen_text, str) or not screen_text.strip():
        return None
    return SHAYARI_SPOKEN.get(screen_text)

def pronunciation_gate_passes(shayari_lines: list[str]) -> bool:
    """Fail-closed: har line ka spoken form hona chahiye."""
    return all(spoken_for_screen(line) is not None for line in shayari_lines)
```

**Integration note:** `needs-pronunciation-review` gate ko `pronunciation_gate_passes(SHAYARI)` call karna hoga. Gate `False` return kare toh status `preview-ready` kabhi nahi milega. (Gate ka exact location NOT VERIFIED — neeche dekho.)

---

## 4) Tests (10 — negative cases samet)

```python
# tests/test_pronunciation_dict.py
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pipeline.reel_factory import SHAYARI, SHAYARI_SPOKEN, spoken_for_screen, pronunciation_gate_passes

DEVANAGARI_RE = r'[\u0900-\u097F]'

def test_spoken_resolution_known_line():
    """Known line → non-empty Devanagari string."""
    result = spoken_for_screen("Mohabbat ka khy kasur tha jalim")
    assert result is not None and len(result) > 0

def test_spoken_text_is_devanagari():
    """Resolved text Devanagari Unicode range mein hona chahiye."""
    result = spoken_for_screen("Mohabbat ka khy kasur tha jalim")
    assert result and all(ord(c) >= 0x0900 and ord(c) <= 0x097F for c in result if not c.isspace())

def test_screen_text_never_mutated():
    """SHAYARI entries unchanged rahen — dict lookup side-effect free hai."""
    original = list(SHAYARI)
    _ = spoken_for_screen(original[0])
    assert SHAYARI == original

def test_spoken_differs_from_screen():
    """Respelling actually hota hai — spoken ≠ screen."""
    screen = "Mohabbat ka khy kasur tha jalim"
    spoken = spoken_for_screen(screen)
    assert spoken is not None and spoken != screen

def test_unknown_line_returns_none():
    """Negative: unknown line → None (fail-closed trigger)."""
    assert spoken_for_screen("Yeh line dict mein nahi hai") is None

def test_empty_string_rejected():
    """Negative: empty string → None."""
    assert spoken_for_screen("") is None

def test_whitespace_only_rejected():
    """Negative: whitespace-only → None."""
    assert spoken_for_screen("   ") is None

def test_non_string_input_rejected():
    """Negative: non-string input → None."""
    assert spoken_for_screen(12345) is None

def test_all_shayari_lines_have_spoken_form():
    """Completeness: har SHAYARI line ka entry hona chahiye."""
    missing = [line for line in SHAYARI if spoken_for_screen(line) is None]
    assert missing == [], f"Missing spoken entries: {missing}"

def test_gate_fails_on_missing_entry():
    """Negative: ek bhi missing → gate False (fail-closed)."""
    assert pronunciation_gate_passes(["Mohabbat ka khy kasur tha jalim", "Unknown line"]) is False

def test_gate_passes_when_all_present():
    """Sab entries present → gate True."""
    assert pronunciation_gate_passes(list(SHAYARI)) is True
```

---

## 5) NOT VERIFIED

| Item | Status |
|---|---|
| `needs-pronunciation-review` gate ka exact file:line | NOT VERIFIED — excerpt mein nahi tha |
| Edge TTS call signature (text kaise pass hota hai) | NOT VERIFIED — excerpt mein sirf voice/rate mention hai |
| Kya `SHAYARI_SPOKEN` kahin aur pehle se partial exist karta hai | NOT VERIFIED — grep nahi kiya |
| `preview-ready` status ka exact set/consume flow | NOT VERIFIED |
| `SHAYARI` ki poori list (sirf 2 lines visible) | NOT VERIFIED — baaki lines ka respelling chahiye |
| `real_photo_rules.py` mein koi pronunciation helper hai | NOT VERIFIED — import se nahi dikhta |
| Quality gate ka exact call order (pronunciation check kab hota hai) | NOT VERIFIED |

---

**Fail-closed summary:** Agar `SHAYARI_SPOKEN` adhura hai, `pronunciation_gate_passes` `False` return karega → `preview-ready` kabhi nahi milega. Gate dheela nahi hua — bas usko data mil gaya.