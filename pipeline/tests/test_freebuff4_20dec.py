import os
HERE = os.path.dirname(__file__)
def src(n):
    return open(os.path.join(HERE, "..", n), encoding="utf-8").read()
assert "_short_kinds" in src("nightly_run.py")
assert "_is_meta_line" in src("reel_factory.py")  # 21 Dec meta safai
print("SAB PASS")
