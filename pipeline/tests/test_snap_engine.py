import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import snap_engine as se
from channel_formats import check_format

def main():
    # 60 reel no-repeat: script/visual/audio teeno alag
    hist, plans = [], []
    for i in range(60):
        p = se.pick_plan(hist, seed=f"snap-{i}", topic=f"topic-{i}")
        assert p["cooldown_ok"]
        plans.append(p); hist.append(p)
    for k in ("script_sig", "visual_sig", "audio_sig", "combo_key"):
        assert len({p[k] for p in plans}) == 60, k
    # 61vi bhi last-60 se alag
    p61 = se.pick_plan(hist, seed="snap-61", topic="topic-61")
    assert p61["combo_key"] not in {p["combo_key"] for p in plans}
    # Modes alag + shayari/song asal photo pakka
    assert se.pick_plan([], kind="shayari")["visual_mode"] == "shayari_photo"
    assert se.pick_plan([], kind="song")["visual_mode"] == "song_video"
    assert len(se.VISUAL_MODES) == 6 and len(se.COMEDY_ENGINES) >= 8
    for m in se.VISUAL_MODES:
        assert check_format("snap", m)
    try:
        check_format("snap", "painting"); assert False
    except ValueError:
        pass
    # Capacity 20/week + 1 long, nightly limit redesign
    cap = se.weekly_capacity()
    assert cap["reels_per_week"] == 20 and cap["long_per_week"] == 1
    assert cap["reels_per_night"] * 7 >= 20
    lim = se.nightly_limits({})
    assert lim["per_channel"]["snap"] == 3 and lim["total"] == 7
    assert lim["song_cap"] == 1
    assert se.nightly_limits({"GENERATION_JOBS_LIMIT": "9"})["total"] == 9
    # History persistent
    state = {}
    se.append_history(state, plans[0])
    assert state["snapHistory"][0]["combo_key"] == plans[0]["combo_key"]
    print("test_snap_engine PASS")

if __name__ == "__main__":
    main()
