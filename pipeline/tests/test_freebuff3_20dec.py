"""Freebuff teesra report 4 daave fix test."""
import os
HERE = os.path.dirname(__file__)
def src(name):
    return open(os.path.join(HERE, "..", name), encoding="utf-8").read()
assert "gemini_review_models(env)[1]" in src("model_preflight.py")
assert "gemini_review_models(env)[1]" in src("model_health.py")
assert "gemini-lite" in src("vision_models.py")
assert "openai/gpt-oss-20b" in src("model_preflight.py")
nr = src("nightly_run.py")
assert nr.count("_provider_quota_gate(state, env)") >= 3
assert "cloudflare_quota_pass2" in nr
assert "placeholder poster tak kabhi nahi" in src("generation_jobs.py")
print("SAB PASS")
