import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
def src(n): return open(os.path.join(os.path.dirname(__file__),"..",n),encoding="utf-8").read()
assert 'kind = "bakchodi"' in src("generation_jobs.py")
assert "clean_script_lines" in src("reel_factory.py")  # 21 Dec meta safai
assert "Roman shayari" in src("reel_factory.py")
assert "done par Approval-ready nahi" in src("song_factory.py")
print("SAB PASS")
