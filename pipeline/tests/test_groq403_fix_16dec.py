"""Groq 403 jad-fix test: asal wajah body se, UA header, model fallback."""
import io
import json
import os
import sys
import tempfile
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import whisper_captions as wc


def _audio():
    fd, p = tempfile.mkstemp(suffix=".mp3")
    os.write(fd, b"fake-audio")
    os.close(fd)
    return p


def _http_error(code, body):
    return urllib.error.HTTPError(
        wc.GROQ_URL, code, "err", {},
        io.BytesIO(json.dumps(body).encode()))


def test_403_wajah_body_se_aati_hai():
    p = _audio()
    def opener(url, body, headers):
        assert headers["User-Agent"] == "channel-manager/1.0"
        raise _http_error(403, {"error": {
            "type": "permission_error", "code": "model_not_allowed",
            "message": "model whisper-large-v3-turbo not allowed"}})
    # fallback bhi fail karega (wahi opener) — dono wajah dikhni chahiye
    result, err = wc._groq_words(p, {"GROQ_API_KEY": "gsk_testkey"}, opener=opener)
    assert result is None
    assert "403" in err and "model_not_allowed" in err, err
    assert "gsk_testkey" not in err
    print("PASS 403 wajah")


def test_turbo_roka_toh_large_v3_chale():
    p = _audio()
    calls = []
    def opener(url, body, headers):
        calls.append(body)
        if b"whisper-large-v3-turbo" in body:
            raise _http_error(403, {"error": {"message": "turbo blocked"}})
        return {"words": [{"word": "abhi", "start": 0.0, "end": 0.5}],
                "text": "abhi"}
    result, err = wc._groq_words(p, {"GROQ_API_KEY": "gsk_testkey"}, opener=opener)
    assert err is None and result["model"] == "whisper-large-v3", (result, err)
    assert len(calls) == 2
    print("PASS model fallback")


def test_429_quota_hint():
    p = _audio()
    def opener(url, body, headers):
        raise _http_error(429, {"error": {"message": "rate limit reached"}})
    result, err = wc._groq_words(p, {"GROQ_API_KEY": "gsk_testkey"}, opener=opener)
    assert result is None and "429" in err and "quota" in err, err
    print("PASS 429 hint")


if __name__ == "__main__":
    test_403_wajah_body_se_aati_hai()
    test_turbo_roka_toh_large_v3_chale()
    test_429_quota_hint()
    print("ALL PASS")
