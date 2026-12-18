"""Key health jaanch test (18 Dec 2026)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import key_health as kh


def _env(**kw):
    base = {name: "x" * 20 for name, _, _, _ in kh.KEYS}
    base.update({
        "NVIDIA_API_KEY": "nvapi-" + "x" * 20,
        "OPENROUTER_API_KEY": "sk-or-" + "x" * 20,
        "GROQ_API_KEY": "gsk_" + "x" * 20,
        "HF_TOKEN": "hf_" + "x" * 20,
        "SUPABASE_URL": "https://example.supabase.co",
    })
    base.update(kw)
    return base


def test_sab_ok():
    rows = kh.key_health(_env())
    assert all(r["haalat"] == "ok" for r in rows), rows


def test_missing_lazmi_warning():
    lines = kh.report_lines(_env(GEMINI_API_KEY=""))
    assert any("::warning::KEY_HEALTH GEMINI_API_KEY=missing" in l
               for l in lines)
    assert any("lazmi_kharab=GEMINI_API_KEY" in l for l in lines)


def test_optional_missing_warning_nahi():
    lines = kh.report_lines(_env(PIXABAY_API_KEY=""))
    assert not any("::warning::" in l and "PIXABAY" in l for l in lines)
    assert any("lazmi_kharab=koi-nahi" in l for l in lines)


def test_galat_format_pakda():
    rows = {r["name"]: r for r in kh.key_health(
        _env(NVIDIA_API_KEY="galat-format-wali-key"))}
    assert rows["NVIDIA_API_KEY"]["haalat"] == "format_shak"


def test_value_kabhi_print_nahi():
    secret = "nvapi-ye-value-print-na-ho-123456"
    lines = kh.report_lines(_env(NVIDIA_API_KEY=secret))
    assert all(secret not in l for l in lines)


def test_pexels_wire_workflow_mein():
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    with open(os.path.join(root, ".github", "workflows", "nightly.yml"),
              encoding="utf-8") as f:
        yml = f.read()
    assert "PEXELS_API_KEY: ${{ secrets.PEXELS_API_KEY }}" in yml
    assert "pipeline/key_health.py" in yml
