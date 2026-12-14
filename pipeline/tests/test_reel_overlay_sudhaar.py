import inspect, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import reel_factory as rf
src = inspect.getsource(rf._overlay_pill)
assert "progress" not in src.lower() or "bilkul nahi" in src
assert "ellipse" not in src, "bindu/dot nahi hona chahiye"
assert "KIND_LABELS" not in src, "sirf channel naam"
assert "CHANNEL_NAMES" in src
full = inspect.getsource(rf.render_with_meta)
assert 'job["kind"] == "shayari"' in full, "shayari text overlay band"
assert '"17"' in full and "192k" in full, "quality sudhaar"
print("PASS reel overlay sudhaar")
