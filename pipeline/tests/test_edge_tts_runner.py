import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
# edge_tts/websockets na hon toh bhi source jaanch chalegi
src = open(os.path.join(os.path.dirname(__file__), "..", "edge_tts_tunnel.py"), encoding="utf-8").read()
assert "os.environ['https_proxy']" not in src, "proxy lazmi wala purana code"
assert "proxy_url()" in src and "sock = tunnel() if proxy_url() else None" in src
assert "TTS khaali" in src
# proxy_url vyavhaar: env saaf -> None (runner), env set -> wahi
try:
    import edge_tts_tunnel as t
    old = {k: os.environ.pop(k, None) for k in ("https_proxy","HTTPS_PROXY","http_proxy","HTTP_PROXY")}
    assert t.proxy_url() is None
    os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"
    assert t.proxy_url() == "http://127.0.0.1:9"
    for k, v in old.items():
        if v: os.environ[k] = v
    os.environ.pop("HTTPS_PROXY", None)
    print("edge-tts runner test PASS (import ke saath)")
except ImportError as e:
    print(f"edge-tts runner test PASS (source jaanch, import skip: {e})")
