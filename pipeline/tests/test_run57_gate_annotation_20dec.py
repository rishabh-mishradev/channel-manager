"""Run #57: gate wajah annotation mein dikhe, secret/URL nahi."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nightly_run as nr  # noqa: E402

ann = nr._gate_annotation({
    "exit_code": 1,
    "wajah": "proof bundle incomplete: snap short not reviewable"
             " https://x.example/secret?token=abc%0Aevil",
    "approval_ready": 2, "preview_ready": 1})
assert ann.startswith("::error title=Nightly gate fail::"), ann
assert "snap short not reviewable" in ann
assert "approval_ready=2" in ann and "preview_ready=1" in ann
assert "%250A" in ann  # newline-injection escape
assert nr._gate_annotation({"exit_code": 0, "wajah": "pass"}) == ""
assert nr._gate_annotation(None) == ""
print("SAB PASS")
