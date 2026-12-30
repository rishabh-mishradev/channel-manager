# 20 Dec 2026 audit: pehla upsert fail + final upsert safal ho toh
# state Approval tak pahunch chuka hai — gate jhootha laal na ho.
# Final bhi fail ho toh asal sync fail, gate laal hi rahe.
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nightly_run as nr

_DONE = {"generation_status": "done", "artifact": "x.mp4",
         "approval_pending": True, "package_ready": True,
         "remote_verified": True, "media_url": "https://m/x.mp4"}


def test_first_fail_final_ok_gate_pass():
    v = nr.gate_verdict({"generation_jobs": [_DONE], "supabase": {
        "synced": False, "final_upsert_ok": True,
        "first_upsert_error": "Timeout"}})
    assert v["exit_code"] == 0, v
    assert v["approval_ready"] == 1


def test_sync_fail_without_final_ok_gate_fail():
    for sb in ({"synced": False},
               {"synced": False, "final_upsert_ok": False},
               {"synced": False, "error": "RuntimeError"}):
        v = nr.gate_verdict({"generation_jobs": [_DONE],
                             "supabase": sb})
        assert v["exit_code"] == 1, (sb, v)


def test_sync_fail_wajah_mein_asal_error_aur_ginati():
    # Run #93: annotation approval_ready=None + bina error wajah.
    v = nr.gate_verdict({
        "generation_jobs": [dict(_DONE, id="j1")],
        "upsert_error": "RuntimeError: app_state likhna fail HTTP 503",
        "supabase": {"synced": False,
                     "error": "RuntimeError: app_state likhna fail "
                              "HTTP 503: upstream"}})
    assert v["exit_code"] == 1, v
    assert "HTTP 503" in v["wajah"], v
    assert v["approval_ready"] == 1, v
    assert v["preview_ready"] == 0, v


def test_all_synced_gate_pass_unchanged():
    v = nr.gate_verdict({"generation_jobs": [_DONE],
                         "supabase": {"synced": True,
                                      "final_upsert_ok": True}})
    assert v["exit_code"] == 0, v

if __name__ == "__main__":
    test_first_fail_final_ok_gate_pass()
    print("PASS first-fail final-ok gate pass")
    test_sync_fail_without_final_ok_gate_fail()
    print("PASS sync-fail bina final-ok gate fail")
    test_sync_fail_wajah_mein_asal_error_aur_ginati()
    print("PASS sync-fail wajah mein asal error + ginati")
    test_all_synced_gate_pass_unchanged()
    print("PASS all-synced gate pass barkarar")
    print("FAILURES: none")
