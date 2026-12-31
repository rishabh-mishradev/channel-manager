import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import supabase_sync as ss
import ace_apply
PASS = FAIL = 0
def chk(n, c):
    global PASS, FAIL
    print(("PASS " if c else "FAIL ") + n)
    PASS, FAIL = PASS + bool(c), FAIL + (not c)

chk("surrogate body", "गाना".encode() in ss._compact_body({"x": "गाना\ud800"}))
chk("timeout retryable", ss._is_statement_timeout(400, "net error: timed out")
    and ss._is_statement_timeout(504, "")
    and not ss._is_statement_timeout(400, "net error: bad host"))
with tempfile.TemporaryDirectory() as d:
    f = os.path.join(d, "a.mp3"); open(f, "wb").write(b"x" * 100)
    st = {"generation_jobs": [{"id": "snap-song-2026-W01"}]}
    r = ace_apply.apply_ace_result(st, {
        "id": "ace-nightly", "generation_status": "done", "file": f,
        "media_url": "https://x/a.mp3", "remote_verified": True})
    chk("ace fallback approval nahi bina vocal", r["approval_ready"] == 0)
    chk("ace purana job overwrite nahi",
        st["generation_jobs"][0]["id"] == "snap-song-2026-W01")
y = open(os.path.join(os.path.dirname(__file__), "..", "..",
         ".github/workflows/nightly.yml")).read()
chk("workflow har-haal copy", "ace-out har-haal copy" in y
    and "ace-status.json" in y and "if-no-files-found: warn" in y)
print(f"{PASS}/{PASS+FAIL}")
sys.exit(1 if FAIL else 0)
