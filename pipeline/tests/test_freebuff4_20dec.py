import os
HERE = os.path.dirname(__file__)
def src(n):
    return open(os.path.join(HERE, "..", n), encoding="utf-8").read()
assert "_short_kinds" in src("nightly_run.py")
assert "_re_meta" in src("reel_factory.py")
print("SAB PASS")
