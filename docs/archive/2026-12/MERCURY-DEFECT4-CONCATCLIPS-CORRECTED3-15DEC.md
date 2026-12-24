# Mercury Defect4 concat_clips corrected round-3 (sirf test file) — 15 Dec 2026 04:50 IST jaanch

Mercury ko function frozen rakh kar sirf test file ka round diya. Pehli koshish length par khaali (16,568 token), dusri safal (22,315 token); kul 38,883 token. Kuch apply/post nahi hua, posting taale band.

## Muse jaanch (asal run, frozen function asal clip_engine copy mein jod kar)
- Pichli 2 chook band: `concatat_clips` typo gayab (sirf summary line mein zikr), setUp mein probe_audio mock har test se pehle reset (reset_mock + side_effect=None + return_value valid) — mock leak band. Loader sys.modules mein seedha assignment karta hai, setdefault nahi.
- Nayi chook: `cls.concat_clips = cls.clip_engine.concat_clips` class par function bandh deta hai, isliye self pehle argument ki jagah ghus jata hai — jaisa aaya waisa 17/17 ERROR (TypeError: multiple values for audio_path).
- Ek line theek karne par (`staticmethod(...)` mein lapet kar) 17/17 PASS — missing/None/[] clip, missing/directory/zero-byte audio, probe raise/None/ok=False/1/"yes"/problems bhara/gayab/None sab block + _run nahi, audio None/"" par -an, valid par 1:a.
- Chhoti kami: missing-clip test error message mein clip ka naam assert nahi karta (function naam deta hai, test jaanchta nahi).
- Nateeja: function pehle se apply-ready tha; test file us ek staticmethod line (+ naam assert) ke baad apply-ready. Asal pipeline mein apply abhi nahi hua.

## Mercury draft
Poora output /tmp/mercury_out_0450.txt mein tha (is run ka).
