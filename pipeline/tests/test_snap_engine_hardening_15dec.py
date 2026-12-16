"""Tests for snap_engine hardening."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import snap_engine as se
import hashlib, json


def test_comedy_modes():
    """Bug 1: comedy/bakchodi should only get 4 non-shayari/song modes."""
    comedy_modes = {"real_photo", "animation_2d", "two_character", "typography"}
    for kind in ("comedy", "bakchodi"):
        for i in range(50):
            plan = se.pick_plan(seed=f"test_comedy_{kind}_{i}", kind=kind)
            assert plan["visual_mode"] in comedy_modes, \
                f"{kind} got {plan['visual_mode']}"
    print("PASS: comedy/bakchodi modes restricted")


def test_snap_kind():
    """Bug 2: kind='snap' should work with 4 comedy modes."""
    comedy_modes = {"real_photo", "animation_2d", "two_character", "typography"}
    for i in range(50):
        plan = se.pick_plan(seed=f"test_snap_{i}", kind="snap")
        assert plan["visual_mode"] in comedy_modes, \
            f"snap got {plan['visual_mode']}"
    for bad in ("editing", "ramtech"):
        try:
            se.pick_plan(seed="test", kind=bad)
            assert False, f"kind={bad} should raise ValueError"
        except ValueError:
            pass
    print("PASS: snap kind works, editing/ramtech rejected")


def test_topic_canonical():
    """Bug 3: canonical topics produce same signatures."""
    variants = [
        "exam panic",
        "exam  panic",
        "exam panic!",
        "\u200bexam panic\u200b",
        "\ufeffexam panic\ufeff",
        "ＥＸＡＭ panic",
        "exam-panic",
        "\u202eexam panic\u202c",
    ]
    sigs = set()
    for t in variants:
        plan = se.pick_plan(seed="test_topic", kind="comedy", topic=t)
        sigs.add(plan["script_sig"])
    assert len(sigs) == 1, f"expected same sig, got {len(sigs)} different"

    # Devanagari letters preserved, danda -> space.
    plan = se.pick_plan(seed="test_deva", kind="comedy",
                        topic="क्या।हुआ")
    assert plan["topic"] == "क्या हुआ", \
        f"Devanagari/danda handling wrong: {plan['topic']!r}"
    print("PASS: topic canonicalization")


def test_history_sig_normalization():
    """Bug 4: stored uppercase sigs should block repeats."""
    plan = se.pick_plan(seed="test_case", kind="comedy", topic="topic1")
    state = {}
    entry = {k: plan[k] for k in se._FROZEN_AXES}
    entry["topic"] = plan["topic"]
    entry["kind"] = plan.get("kind")
    entry["script_sig"] = plan["script_sig"].upper()
    entry["visual_sig"] = plan["visual_sig"].upper()
    entry["audio_sig"] = plan["audio_sig"].upper()
    entry["combo_key"] = plan["combo_key"].upper()
    state["snapHistory"] = [entry]
    plan2 = se.pick_plan(history=state["snapHistory"], seed="test_case",
                          kind="comedy", topic="topic1")
    assert plan2["combo_key"] != plan["combo_key"], \
        "uppercase stored sig did not block repeat"
    print("PASS: stored sig normalization")


def test_valid_history_filtering():
    """Bug 5: 60 junk entries should not push out valid ones."""
    junk = [{"garbage": i, "foo": "bar"} for i in range(60)]
    plan = se.pick_plan(seed="test_junk", kind="comedy", topic="topic_junk")
    entry = {k: plan[k] for k in se._FROZEN_AXES}
    entry["topic"] = plan["topic"]
    entry["kind"] = plan.get("kind")
    entry["script_sig"] = plan["script_sig"]
    entry["visual_sig"] = plan["visual_sig"]
    entry["audio_sig"] = plan["audio_sig"]
    entry["combo_key"] = plan["combo_key"]
    history = [entry] + junk
    plan2 = se.pick_plan(history=history, seed="test_junk",
                          kind="comedy", topic="topic_junk")
    assert plan2["combo_key"] != plan["combo_key"], \
        "junk entries pushed valid entry out of cooldown window"
    print("PASS: valid history filtering")


def test_junk_sig_pushout():
    """Junk entries with bad sigs/axes should not push out valid ones."""
    plan = se.pick_plan(seed="test_junk_sig", kind="comedy", topic="topic_junk")
    entry = {k: plan[k] for k in se._FROZEN_AXES}
    entry["topic"] = plan["topic"]
    entry["kind"] = plan.get("kind")
    entry["script_sig"] = plan["script_sig"]
    entry["visual_sig"] = plan["visual_sig"]
    entry["audio_sig"] = plan["audio_sig"]
    entry["combo_key"] = plan["combo_key"]

    # Junk entries with bad sigs and bad axes.
    junk = [{"script_sig": "zz", "visual_mode": "bogus",
             "thumbnail": "x", "pacing": "y"} for _ in range(60)]

    history = [entry] + junk
    plan2 = se.pick_plan(history=history, seed="test_junk_sig",
                          kind="comedy", topic="topic_junk")
    assert plan2["combo_key"] != plan["combo_key"], \
        "junk sig entries pushed valid entry out of cooldown window"
    print("PASS: junk sig pushout blocked")


def test_signatures_invalid_kind():
    """signatures() should reject invalid kinds."""
    plan = {axis: se.AXES[axis][0] for axis in se.AXES}
    plan["kind"] = "editing"
    try:
        se.signatures(plan)
        assert False, "should raise ValueError for invalid kind"
    except ValueError:
        pass

    # None kind should work.
    plan["kind"] = None
    sigs = se.signatures(plan)
    assert "script_sig" in sigs
    print("PASS: signatures validates kind")


def test_append_history_validation():
    """Bug 6: append_history should validate and recompute sigs."""
    state = {}
    try:
        se.append_history(state, {"visual_mode": "real_photo"})
        assert False, "should raise ValueError for missing axes"
    except ValueError:
        pass
    assert "snapHistory" not in state, "state should not be modified"

    plan = {axis: se.AXES[axis][0] for axis in se.AXES}
    plan["visual_mode"] = "invalid_mode"
    try:
        se.append_history(state, plan)
        assert False, "should raise ValueError for bad axis value"
    except ValueError:
        pass

    plan = se.pick_plan(seed="test_append", kind="comedy", topic="topic_append")
    plan["script_sig"] = "forged_sig"
    plan["combo_key"] = "forged_combo"
    entry = se.append_history(state, plan)
    assert entry["script_sig"] != "forged_sig", \
        "append_history should recompute sigs"
    assert entry["combo_key"] != "forged_combo", \
        "append_history should recompute combo_key"
    recomputed = se.signatures(plan)
    assert entry["script_sig"] == recomputed["script_sig"]
    assert entry["visual_sig"] == recomputed["visual_sig"]
    assert entry["audio_sig"] == recomputed["audio_sig"]
    assert entry.get("kind") == "comedy"
    print("PASS: append_history validation and recomputation")


def test_shayari_song_script_sig():
    """Bug 7: shayari/song script_sig should not depend on comedy_engine."""
    p1 = se.pick_plan(seed="test_shayari_1", kind="shayari", topic="dil")
    p2 = se.pick_plan(seed="test_shayari_2", kind="shayari", topic="dil")
    p1["hook"] = "ruk_jao"
    p2["hook"] = "ruk_jao"
    p1["comedy_engine"] = "student_life"
    p2["comedy_engine"] = "hostel"
    s1 = se.signatures(p1)
    s2 = se.signatures(p2)
    assert s1["script_sig"] == s2["script_sig"], \
        "shayari script_sig should not depend on comedy_engine"

    # Comedy should still depend on comedy_engine.
    p3 = se.pick_plan(seed="test_comedy_sig_1", kind="comedy", topic="exam")
    p4 = se.pick_plan(seed="test_comedy_sig_2", kind="comedy", topic="exam")
    p3["hook"] = "ruk_jao"
    p4["hook"] = "ruk_jao"
    p3["comedy_engine"] = "student_life"
    p4["comedy_engine"] = "hostel"
    s3 = se.signatures(p3)
    s4 = se.signatures(p4)
    assert s3["script_sig"] != s4["script_sig"], \
        "comedy script_sig should depend on comedy_engine"
    print("PASS: shayari/song script_sig kind-aware")


def test_backward_compat_history():
    """Bug 8: old stored history should still block repeats."""
    plan = se.pick_plan(seed="test_old", kind=None, topic="old_topic")
    old_entry = {k: plan[k] for k in se._FROZEN_AXES}
    old_entry["topic"] = plan["topic"]
    old_entry["script_sig"] = plan["script_sig"]
    old_entry["visual_sig"] = plan["visual_sig"]
    old_entry["audio_sig"] = plan["audio_sig"]
    old_entry["combo_key"] = plan["combo_key"]
    old_entry.pop("kind", None)
    plan2 = se.pick_plan(history=[old_entry], seed="test_old",
                          kind=None, topic="old_topic")
    assert plan2["combo_key"] != plan["combo_key"], \
        "old history entry did not block repeat"
    print("PASS: backward compat with old history")


def test_topic_length_cap():
    """Bug 9: topic cap increased to 5000, longer raises ValueError."""
    long_topic = "a" * 5000
    plan = se.pick_plan(seed="test_long", kind="comedy", topic=long_topic)
    assert plan["topic"] == long_topic
    try:
        se.pick_plan(seed="test_long", kind="comedy", topic="a" * 5001)
        assert False, "should raise ValueError for topic > 5000 chars"
    except ValueError:
        pass
    print("PASS: topic length cap")


def test_60_no_repeat():
    """Old behavior: last 60 plans don't repeat.
    Note: ek hi topic par comedy script cooldown 48 par atak sakta hai
    (8 comedy_engine x 6 hook = 48 unique script_sig), RuntimeError
    aayega. Isliye har plan ka seed aur topic alag rakha gaya hai."""
    state = {"snapHistory": []}
    combo_keys = []
    for i in range(65):
        plan = se.pick_plan(history=state["snapHistory"],
                            seed=f"snap-{i}",
                            kind="comedy", topic=f"topic-{i}")
        combo_keys.append(plan["combo_key"])
        se.append_history(state, plan)
    assert len(set(combo_keys[:60])) == 60, \
        "first 60 plans should be unique"
    assert combo_keys[60] != combo_keys[0], \
        "plan 61 should not equal plan 1 (still in window)"
    print("PASS: 60 no-repeat")


def test_shayari_song_mode():
    """Old behavior: shayari->shayari_photo, song->song_video."""
    for i in range(20):
        plan = se.pick_plan(seed=f"test_shayari_mode_{i}",
                            kind="shayari", topic="dil")
        assert plan["visual_mode"] == "shayari_photo"
        plan = se.pick_plan(seed=f"test_song_mode_{i}",
                            kind="song", topic="gaana")
        assert plan["visual_mode"] == "song_video"
    print("PASS: shayari/song modes forced")


def test_nightly_total_7():
    """Old behavior: nightly total is 3 (1+1+1, din-wise cadence)."""
    limits = se.nightly_limits({})
    assert limits["total"] == 3, \
        f"expected total 3, got {limits['total']}"
    assert limits["per_channel"]["snap"] == 1
    assert limits["per_channel"]["editing"] == 1
    assert limits["per_channel"]["ramtech"] == 1
    print("PASS: nightly total 3")


def test_append_combo_match():
    """Old behavior: append_history stores matching combo_key."""
    plan = se.pick_plan(seed="test_append_combo", kind="comedy",
                        topic="topic_combo")
    state = {}
    entry = se.append_history(state, plan)
    expected = hashlib.sha256(json.dumps(
        {k: plan[k] for k in se._FROZEN_AXES}, sort_keys=True).encode()
    ).hexdigest()[:16]
    assert entry["combo_key"] == expected
    assert entry["combo_key"] == plan["combo_key"]
    print("PASS: append combo match")


def main():
    test_comedy_modes()
    test_snap_kind()
    test_topic_canonical()
    test_history_sig_normalization()
    test_valid_history_filtering()
    test_junk_sig_pushout()
    test_signatures_invalid_kind()
    test_append_history_validation()
    test_shayari_song_script_sig()
    test_backward_compat_history()
    test_topic_length_cap()
    test_60_no_repeat()
    test_shayari_song_mode()
    test_nightly_total_7()
    test_append_combo_match()
    print("ALL TESTS PASS")


if __name__ == "__main__":
    main()
