"""27 Dec 2026 audio chain root-fix: 3 asal defects ke behaviour test.

1) ASR copy (loudnorm/MP3 encoder padding) ka aakhiri shabd asal WAV
   duration se pal-bhar aage nikal sakta hai. Pehle sahih gaana bhi
   "word/line timestamp out of range" par WAITING_FOR_LYRIC_ALIGNMENT
   ho jata tha. Ab sirf chhota (<=0.5s) overshoot audio ke ant par
   clamp hota hai, bada overshoot pehle jaisa fail hai.
2) Best-of-N batch extraction sab takes ko out_dir root mein likhta
   tha — same basename wala take pehle take ko overwrite kar deta
   tha (best-of-N mein ek hi audio N baar). Ab har take apna folder.
3) Poll-timeout ke baad agla run check-existing karta hai, par batch
   manifest ki ids {base}-s1..sN hoti hain aur check base id se match
   karta tha -> 0 match -> naya 6-take batch push (quota dugna).
   Ab existing batch output ke saare takes reuse hote hain, push nahi.
"""
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import generation_jobs as gj  # noqa: E402
import kaggle_api as ka  # noqa: E402
from song_lyric_alignment import (  # noqa: E402
    align_reference_lyrics,
    validate_word_timestamps,
)


def _wav(seed=0):
    """1.2s 16k mono PCM WAV; seed ke hisaab se alag samples."""
    rate = 16000
    n = int(rate * 1.2)
    frames = bytearray()
    step = (seed % 7) + 1
    for i in range(n):
        v = ((i * step * 37) % 4000) - 2000
        frames += int(v).to_bytes(2, "little", signed=True)
    data = bytes(frames)
    return (b"RIFF" + (36 + len(data)).to_bytes(4, "little")
            + b"WAVEfmt " + (16).to_bytes(4, "little")
            + (1).to_bytes(2, "little") + (1).to_bytes(2, "little")
            + rate.to_bytes(4, "little")
            + (rate * 2).to_bytes(4, "little")
            + (2).to_bytes(2, "little") + (16).to_bytes(2, "little")
            + b"data" + len(data).to_bytes(4, "little") + data)


def _zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return buf.getvalue()


def _batch_zip(base_id, seeds, lyrics):
    """Live shape: manifest absolute paths + member <job>/output.wav.

    Saare takes ka basename jaan-bujh kar same ("output.wav") rakha
    hai taaki collision defect pakda jaye.
    """
    sha = hashlib.sha256(lyrics.encode("utf-8")).hexdigest()
    jobs, entries = [], {}
    for i, seed in enumerate(seeds):
        jid = f"{base_id}-s{i + 1}"
        member = f"{jid}/output.wav"
        data = _wav(seed)
        entries[member] = data
        jobs.append({
            "id": jid, "status": "audio-ready", "seed": seed,
            "lyrics_sha256": sha,
            "files": [{"file": f"/kaggle/working/ace_out/{member}",
                       "bytes": len(data)}]})
    entries["manifest.json"] = json.dumps({"jobs": jobs}).encode("utf-8")
    return _zip(entries)


class AlignmentTailClamp(unittest.TestCase):
    def _timed(self, tokens, step=0.55):
        return [{"word": w, "start": round(i * step, 3),
                 "end": round(i * step + 0.5, 3)}
                for i, w in enumerate(tokens)]

    def test_last_word_padding_overshoot_aligns(self):
        line = "कल की बात है याद मुझे"
        words = self._timed(line.split())
        words[-1]["end"] = 3.15  # audio 3.0s, last word 0.15s aage
        out = align_reference_lyrics([line], words, 3.0)
        self.assertEqual(out["status"], "ALIGNED", out["problems"])
        self.assertEqual(validate_word_timestamps(out, 3.0), [])
        self.assertEqual(out["lines"][0]["end"], 3.0)
        self.assertEqual(out["lines"][0]["words"][-1]["end"], 3.0)

    def test_bada_overshoot_ab_bhi_fail(self):
        line = "कल की बात है याद मुझे"
        words = self._timed(line.split())
        words[-1]["end"] = 6.0  # 3.0s audio se 3s aage — mismatch
        out = align_reference_lyrics([line], words, 3.0)
        self.assertEqual(out["status"], "WAITING_FOR_LYRIC_ALIGNMENT")
        self.assertTrue(out["problems"])

    def test_word_audio_se_bahar_shuru_ab_bhi_fail(self):
        line = "कल की बात है याद मुझे"
        words = self._timed(line.split())
        words[-1]["start"] = 3.1
        words[-1]["end"] = 3.3
        out = align_reference_lyrics([line], words, 3.0)
        self.assertEqual(out["status"], "WAITING_FOR_LYRIC_ALIGNMENT")


class BatchTakesIsolated(unittest.TestCase):
    LYRICS = "कल की बात है याद मुझे"
    SEEDS = [11, 22, 33]

    def _job(self):
        return {"id": "ace-song", "lyrics": self.LYRICS,
                "style": "sad ballad", "bpm": 84, "duration": 30,
                "vocal_language": "hi", "seed": self.SEEDS[0],
                "batch_seeds": list(self.SEEDS)}

    def test_same_basename_takes_overwrite_nahi(self):
        zbytes = _batch_zip("ace-song", self.SEEDS, self.LYRICS)
        pushes = []

        def fake_push(env, job, opener=None):
            pushes.append(job)
            return {"versionNumber": 9}

        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(ka, "configured", return_value=True), \
                mock.patch.object(ka, "push_kernel", side_effect=fake_push), \
                mock.patch.object(ka, "kernel_status_detail",
                                  return_value={"status": "complete",
                                                "detail": ""}), \
                mock.patch.object(ka, "download_output",
                                  return_value=zbytes):
            res = ka.run_song_job(
                self._job(), td,
                env={"KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k"},
                sleep=lambda s: None)
            takes = res.get("takes") or []
            files = [t.get("audio_file") for t in takes]
            blobs = [Path(p).read_bytes() for p in files if p]
            self.assertEqual(res.get("status"), "audio-ready", res)
            self.assertEqual(len(pushes), 1)
            self.assertEqual(len(set(files)), 3)
            self.assertEqual(len(set(blobs)), 3)
            self.assertEqual([t.get("seed") for t in takes], self.SEEDS)
            # Har take ka apna folder, file exist + seed-matching bytes.
            for i, t in enumerate(takes):
                self.assertTrue(os.path.isfile(t["audio_file"]),
                                t["audio_file"])
                self.assertEqual(Path(t["audio_file"]).read_bytes(),
                                 _wav(self.SEEDS[i]))
                self.assertIn(f"take-{i + 1}", t["audio_file"])

    def test_existing_batch_output_reuse_bina_naya_push(self):
        zbytes = _batch_zip("ace-song", self.SEEDS, self.LYRICS)
        pushes = []

        def fake_push(*a, **k):
            pushes.append(a)
            return {"versionNumber": 99}

        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(ka, "configured", return_value=True), \
                mock.patch.object(ka, "push_kernel", side_effect=fake_push), \
                mock.patch.object(ka, "kernel_status_detail",
                                  return_value={"status": "complete",
                                                "detail": ""}), \
                mock.patch.object(ka, "download_output",
                                  return_value=zbytes):
            res = ka.run_song_job(
                self._job(), td,
                env={"KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k",
                     "KAGGLE_CHECK_EXISTING_FIRST": "1"},
                sleep=lambda s: None, expected_version=9)
            takes = res.get("takes") or []
            files = [t.get("audio_file") for t in takes]
            self.assertEqual(res.get("status"), "audio-ready", res)
            self.assertEqual(pushes, [])
            self.assertTrue(res.get("reused_existing"))
            self.assertEqual(res.get("ok_count"), 3)
            self.assertEqual([t.get("seed") for t in takes], self.SEEDS)
            self.assertEqual(len(set(files)), 3)
            for p in files:
                self.assertTrue(os.path.isfile(p), p)


class BatchSeedsHarRaatNaye(unittest.TestCase):
    def test_batch_fail_ke_baad_har_raat_naya_batch_seed(self):
        # Pehle vocal_attempts_total 9 par cap hota tha — 5th raat se
        # (attempt_total=9, attempt=3) wahi reh kar har raat bilkul
        # wahi 6 batch seeds aate the; agar woh batch fail ho toh
        # gaana hamesha ke liye atak jata. Ab total badhta rehta hai.
        orig_run, orig_ver = gj._run_song, gj._verify_song_vocals
        seeds = []
        with tempfile.TemporaryDirectory() as td:
            files = []
            for i in range(2):
                p = os.path.join(td, f"take{i}.wav")
                Path(p).write_bytes(b"RIFF" + b"\x00" * 100)
                files.append(p)

            def fake_song(item, out_dir, env):
                imp = item.get("song_improvement") or {}
                seed = (imp.get("escalation") or {}).get("seed") or 111
                takes = []
                for i, p in enumerate(files):
                    takes.append({
                        "generation_status": "done", "file": p,
                        "seed": seed + i, "style_sha256": "s" * 64,
                        "lyrics_sha256": "l" * 64,
                        "audio_report": {"duration_seconds": 40.0}})
                return dict(takes[0], takes=takes)

            def fake_verify(path, lines, env, audio_report=None):
                return {
                    "voice": True, "vocal_verified": False,
                    "lyric_alignment_verified": False,
                    "status": "WAITING_FOR_VOCAL_REVIEW",
                    "reason": "lyric match too low (0.50)",
                    "vocal_report": {
                        "status": "WAITING_FOR_VOCAL_REVIEW",
                        "singing_confidence": 0.4,
                        "lyric_match": {
                            "score": 0.50, "matched_words": 5,
                            "expected_words": 10,
                            "missing_lines": ["कभी ज़रूरत बन जाएगी"]},
                        "whisper_route": "groq-whisper"},
                    "alignment": {}}

            gj._run_song, gj._verify_song_vocals = fake_song, fake_verify
            try:
                item = {"id": "song88n", "channel": "snap",
                        "kind": "song", "reel_kind": "song",
                        "lines": ["अभी शौक के लिए लिखता हूँ",
                                  "कभी ज़रूरत बन जाएगी"]}
                for _night in range(7):
                    out = gj._run_reel(dict(item), td,
                                       {"SONG_DETERMINISTIC_FALLBACK": "false"})
                    self.assertEqual(out.get("generation_status"),
                                     "WAITING_FOR_VOCAL_REVIEW")
                    imp = out.get("song_improvement") or {}
                    es = imp.get("escalation") or {}
                    seeds.append(es.get("seed"))
                    for k in ("song_improvement", "vocal_attempts",
                              "vocal_attempts_total",
                              "vocal_attempts_lyrics_sha"):
                        if k in out:
                            item[k] = out[k]
            finally:
                gj._run_song, gj._verify_song_vocals = orig_run, orig_ver
        self.assertTrue(all(isinstance(s, int) for s in seeds), seeds)
        self.assertEqual(len(set(seeds)), len(seeds), seeds)


if __name__ == "__main__":
    unittest.main(verbosity=2)
