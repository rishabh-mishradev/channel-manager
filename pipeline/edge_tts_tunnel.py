import asyncio, os, ssl, socket, sys
from urllib.parse import urlparse
import websockets
from edge_tts.constants import WSS_URL, WSS_HEADERS, SEC_MS_GEC_VERSION
from edge_tts.drm import DRM
from edge_tts.communicate import connect_id
from edge_tts.protocol import mkssml, ssml_headers_plus_data, date_to_string
from edge_tts.config import TTSConfig
import datetime

def proxy_url():
    # Runner (GitHub) par proxy nahi hota, seedha net hai; VM par
    # https_proxy hai. Pehle code proxy lazmi maangta tha, isliye
    # runner par KeyError se awaaz girti thi aur gate block hota tha.
    for k in ("https_proxy", "HTTPS_PROXY", "http_proxy", "HTTP_PROXY"):
        v = (os.environ.get(k) or "").strip()
        if v:
            return v
    return None

def tunnel():
    p = urlparse(proxy_url())
    s = socket.create_connection((p.hostname, p.port), timeout=20)
    req = f"CONNECT speech.platform.bing.com:443 HTTP/1.1\r\nHost: speech.platform.bing.com:443\r\n\r\n"
    s.sendall(req.encode())
    buf=b""
    while b"\r\n\r\n" not in buf:
        chunk=s.recv(4096)
        if not chunk: raise RuntimeError("proxy closed")
        buf+=chunk
    print("proxy resp:", buf.split(b"\r\n")[0])
    return s

async def synth(text, voice, out, rate="+0%", pitch="+0Hz"):
    sock = tunnel() if proxy_url() else None
    url = f"{WSS_URL}&ConnectionId={connect_id()}&Sec-MS-GEC={DRM.generate_sec_ms_gec()}&Sec-MS-GEC-Version={SEC_MS_GEC_VERSION}"
    # websockets with pre-connected TLS socket: use ws:// URI, ssl=None
    ws_url = url
    headers = DRM.headers_with_muid(WSS_HEADERS)
    headers.pop('Sec-WebSocket-Version', None)
    headers['Accept-Encoding']='gzip, deflate'
    _ca = os.environ.get('SSL_CERT_FILE')
    _ssl = ssl.create_default_context(cafile=_ca if _ca and os.path.exists(_ca) else None)
    _kw = dict(ssl=_ssl, additional_headers=headers, max_size=None)
    if sock is not None:
        _kw.update(sock=sock, server_hostname="speech.platform.bing.com")
    async with websockets.connect(ws_url, **_kw) as ws:
        await ws.send('X-Timestamp:'+date_to_string()+'\r\nContent-Type:application/json; charset=utf-8\r\nPath:speech.config\r\n\r\n{"context":{"synthesis":{"audio":{"metadataoptions":{"sentenceBoundaryEnabled":"false","wordBoundaryEnabled":"true"},"outputFormat":"audio-24khz-48kbitrate-mono-mp3"}}}}')
        cfg = TTSConfig(voice=voice, rate=rate, volume="+0%", pitch=pitch, boundary="WordBoundary")
        ssml = mkssml(cfg, text)
        await ws.send(ssml_headers_plus_data(connect_id(), date_to_string(), ssml))
        audio=b""
        async for msg in ws:
            if isinstance(msg, bytes):
                hlen = int.from_bytes(msg[:2],'big')
                header = msg[2:2+hlen]
                if b"Path:audio" in header:
                    audio += msg[2+hlen:]
            else:
                if "Path:turn.end" in msg:
                    break
    if len(audio) < 2000:
        raise RuntimeError(f"TTS khaali/chhoti audio: {len(audio)} bytes")
    open(out,'wb').write(audio)
    print(out, len(audio))

if __name__=="__main__":
    asyncio.run(synth(sys.argv[1], sys.argv[2], sys.argv[3],
                      sys.argv[4] if len(sys.argv)>4 else "+0%",
                      sys.argv[5] if len(sys.argv)>5 else "+0Hz"))
