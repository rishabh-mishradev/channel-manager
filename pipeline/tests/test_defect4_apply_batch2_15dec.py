"""Defect 4 apply batch 2 (15 Dec) — silent/creative loud-block probes.
Offline: chhote ffmpeg fixture, network nahi, posting taale chhue nahi."""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

PASS = FAIL = 0


def check(name, cond):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS", name)
    else:
        FAIL += 1
        print("FAIL", name)


def ff(args):
    subprocess.run(["ffmpeg", "-y", "-v", "error"] + args,
                   check=True, capture_output=True)


with tempfile.TemporaryDirectory() as d:
    import clip_engine as ce
    import dry_run
    import generation_jobs as gj
    import media_probe as mp
    import reel_factory as rf
    import song_video as sv
    import whisper_captions as wc

    silent = os.path.join(d, "silent.mp4")
    loud = os.path.join(d, "loud.mp4")
    base = ["-f", "lavfi", "-i", "color=navy:s=1080x1920:r=24",
            "-f", "lavfi"]
    ff(base + ["-i", "anullsrc=cl=stereo:r=48000", "-t", "4",
               "-c:v", "libx264", "-pix_fmt", "yuv420p",
               "-c:a", "aac", silent])
    ff(base + ["-i", "sine=frequency=440:sample_rate=48000", "-t", "4",
               "-c:v", "libx264", "-pix_fmt", "yuv420p",
               "-c:a", "aac", loud])

    silent_mp3 = os.path.join(d, "silent.mp3")
    ff(["-f", "lavfi", "-i", "anullsrc=cl=stereo:r=48000", "-t", "4",
        "-c:a", "libmp3lame", "-b:a", "128k", silent_mp3])
    r = mp.probe_media(silent)
    check("media_probe silent blocked", not r["ok"] and
          r.get("max_volume_db") is not None)
    r = mp.probe_media(loud)
    check("media_probe loud pass", r["ok"])
    check("media_probe malformed path", not mp.probe_media(None)["ok"])
    check("probe_audio silent blocked",
          not mp.probe_audio(silent)["ok"])
    check("dry_run silent blocked", not dry_run.probe_media(silent)["ok"])
    check("dry_run loud pass", dry_run.probe_media(loud)["ok"])

    try:
        ce.concat_clips([os.path.join(d, "gayab.mp4")],
                        os.path.join(d, "c.mp4"))
        check("concat missing clip raises", False)
    except Exception as e:
        check("concat missing clip raises", "gayab" in str(e))
    try:
        ce.apply_loudnorm(silent, os.path.join(d, "ln.mp4"))
        check("loudnorm silent raises", False)
    except Exception:
        check("loudnorm silent raises", True)

    words = [{"word": "hi", "start": 0, "end": 1}]
    out = wc.caption_video(silent, os.path.join(d, "cap.mp4"),
                           words=words)
    check("caption silent error", "error" in out)
    out = wc.caption_video(loud, os.path.join(d, "cap2.mp4"),
                           audio_path=os.path.join(d, "gayab.m4a"),
                           words=words)
    check("caption missing audio error", "error" in out)

    try:
        rf.render_with_meta({"id": "x", "kind": "song", "channel": "snap"},
                            ["line"], d,
                            audio_path=os.path.join(d, "gayab.wav"))
        check("reel_factory missing audio raises", False)
    except ValueError:
        check("reel_factory missing audio raises", True)

    try:
        sv.render_song_outputs({"id": "x", "channel": "snap"}, ["line"],
                               d, os.path.join(d, "gayab.wav"))
        check("song_video missing audio raises", False)
    except ValueError:
        check("song_video missing audio raises", True)

    # _download_media: private IP bina network ke blocked
    for url in ("https://127.0.0.1/x.mp4", "http://example.com/x.mp4",
                "https://[::1]/x.mp4"):
        try:
            gj._download_media(url, d)
            check(f"download blocked {url}", False)
        except Exception:
            check(f"download blocked {url}", True)

    # run_queued_jobs env=None purana contract (os.environ) crash nahi
    summary = gj.run_queued_jobs({}, d)
    check("run_queued env None ok", summary == [])

    # Explicit HF routes are disabled: a stale config cannot spend
    # ZeroGPU quota, and it must not silently submit to any provider.
    calls = []
    old = dict(gj.ACE_SUBMITTERS)
    try:
        gj.ACE_SUBMITTERS.update({
            "official": lambda *a, **k: calls.append("official"),
            "fallback": lambda *a, **k: calls.append("fallback"),
        })
        item = {"id": "s1", "channel": "snap",
                "lyrics": "\\n".join([
                    "Abhi shok ke liye likhta hu",
                    "Kabhi jarurat ban jayegi",
                    "Aaj lafzon mein bayaan karta hoon",
                    "Kal yehi mohabbat ban jayegi",
                ])}
        res = gj._run_song(item, d, {"HF_TOKEN": "test-only",
                                     "ACE_ENABLED": "true",
                                     "ACE_ROUTE": "official"})
        check("run_song explicit HF route fail-closed",
              res["generation_status"] == "blocked"
              and "HF ZeroGPU route disabled" in res["generation_error"]
              and calls == [])
    finally:
        gj.ACE_SUBMITTERS.clear()
        gj.ACE_SUBMITTERS.update(old)

print(f"TOTAL {PASS} pass {FAIL} fail")
sys.exit(1 if FAIL else 0)
