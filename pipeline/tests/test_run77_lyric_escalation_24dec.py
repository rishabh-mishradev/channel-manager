"""Run #77 jad: gaana ACE tak pahuncha, lyric match 3/21.
Improvement extraction galat jagah dhundhta tha, doosri koshish
pehli jaisi thi. Ab failed line line_matches se, escalation se
chorus repeat + sparse + duration cap + bpm + pakka seed.
Gate 0.85/per-line 2/3 barkarar — galat gaana ab bhi rukta hai."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs as gj
import reel_factory as rf
import song_factory as sf
from song_vocal_quality import _lyric_match

LINES = ["Abhi shok ke liye likhta hu", "Kabhi jarurat ban jayegi",
         "Aaj lafzon mein bayaan karta hoon,",
         "Kal yehi mohabbat ban jayegi"]
ok = fail = 0
def check(name, cond):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name)
    ok, fail = ok + bool(cond), fail + (not cond)

voc = {"reason": "lyric match too low (0.14, 3/21 shabd); "
                 "lyric line coverage below 2/3: Abhi shok",
       "vocal_report": {"lyric_match": {"line_matches": [
           {"line": LINES[0], "matched_words": 1, "expected_words": 6},
           {"line": LINES[1], "matched_words": 1, "expected_words": 4},
           {"line": LINES[2], "matched_words": 1, "expected_words": 6},
           {"line": LINES[3], "matched_words": 0, "expected_words": 5}]}}}
imp1 = gj._song_improvement_from_vocal(voc, attempt=1)
check("failed lines line_matches se", imp1["failed_lines"] == LINES)
check("style mein bakwaas nahi",
      "lyric match too low" not in imp1["style_addition"])
# Run #87 jad fix: failed line caption mein NAHI jaati (caption freeze).
check("failed line style mein nahi (caption freeze)",
      LINES[0] not in imp1["style_addition"]
      and "pay special attention" not in imp1["style_addition"])
check("esc1 chorus band+sparse (run83 saboot)", imp1["escalation"]["chorus_repeat"] is False
      and "sparse" in imp1["style_addition"])
imp2 = gj._song_improvement_from_vocal(voc, attempt=2)
check("esc2 aur sakht, wahi caption frozen",
      imp2["escalation"]["duration_cap"] < imp1["escalation"]["duration_cap"]
      and imp2["escalation"]["seed"] != imp1["escalation"]["seed"]
      and imp2["style_addition"] == imp1["style_addition"]
      and imp2["style_sha256"] == imp1["style_sha256"])
p = rf.ace_payload(["अभी शौक के लिए लिखता हूँ", "कभी ज़रूरत बन जाएगी",
                    "आज लफ़्ज़ों में बयान करता हूँ", "कल यही मोहब्बत बन जाएगी"],
                   env={}, chorus_repeat=True, seed=7703, duration=40, bpm=76)
check("payload chorus repeat", "[Chorus]" in p["lyrics"]
      and p["lyrics"].count("अभी शौक") == 2)
# Guarantee-C: item duration 40 shabd-floor (42 shabd chorus
# samet -> 42s) se neeche hai, floor jeetega.
check("payload seed/duration/bpm",
      (p["seed"], p["duration"], p["bpm"]) == (7703, 42, 76))
check("contract seed ok", sf.ace_payload_contract(p) == [])
try:
    rf.ace_payload(["line"], env={}, seed="x"); check("galat seed reject", False)
except ValueError:
    check("galat seed reject", True)
# Gate barkarar: galat gaana rukta hai, sahi chalta hai
def words(t): return [{"word": w, "start": i*2.0, "end": i*2.0+1.5}
                      for i, w in enumerate(t.split())]
check("galat gaana score kam",
      _lyric_match(LINES, words("la la la kuch aur hi gaya gaya"))["score"] < 0.35)
check("sahi gaana score pass", _lyric_match(
    LINES, words("abhi shok ke liye likhta hu kabhi jarurat ban jayegi "
                 "aaj lafzon mein bayaan karta hoon kal yehi mohabbat "
                 "ban jayegi"))["score"] >= 0.85)
print(f"{ok} PASS / {fail} FAIL")
sys.exit(1 if fail else 0)
