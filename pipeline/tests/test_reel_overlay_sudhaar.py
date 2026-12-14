import inspect, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import reel_factory as rf
src = inspect.getsource(rf._overlay_pill)
# sirf progress bindu/dots nahi; logo pehle jaisa (channel + kind + gola)
assert "KIND_LABELS" in src and "CHANNEL_NAMES" in src
assert src.count("ellipse") == 1, "sirf logo gola, progress dots nahi"
full = inspect.getsource(rf.render_with_meta)
assert "_drawtext_chain(job, line, dur, tmp, timings)" in full
assert 'job["kind"] == "shayari"' not in full.split("_drawtext_chain")[0][-200:], "shayari text wapas"
print("PASS reel overlay pehle jaisa, bindu nahi")
