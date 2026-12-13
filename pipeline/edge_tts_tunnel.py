import asyncio, os, ssl, socket, sys
from urllib.parse import urlparse
import websockets
from edge_tts.constants import WSS_URL, WSS_HEADERS, SEC_MS_GEC_VERSION
from edge_tts.drm import DRM
from edge_tts.communicate import connect_id
from edge_tts.protocol import mkssml, ssml_headers_plus_data, date_to_string
from edge_tts.config import TTSConfig
import datetime

def tunnel():
    p = urlparse(os.environ['https_proxy'])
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
    sock = tunnel()
    url = f"{WSS_URL}&ConnectionId={connect_id()}&Sec-MS-GEC={DRM.generate_sec_ms_gec()}&Sec-MS-GEC-Version={SEC_MS_GEC_VERSION}"
    # websockets with pre-connected TLS socket: use ws:// URI, ssl=None
    ws_url = url
    headers = DRM.headers_with_muid(WSS_HEADERS)
    headers.pop('Sec-WebSocket-Version', None)
    headers['Accept-Encoding']='gzip, deflate'
    async with websockets.connect(ws_url, sock=sock, ssl=ssl.create_default_context(cafile=os.environ.get('SSL_CERT_FILE')), server_hostname="speech.platform.bing.com", additional_headers=headers, max_size=None) as ws:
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
    open(out,'wb').write(audio)
    print(out, len(audio))

if __name__=="__main__":
    asyncio.run(synth(sys.argv[1], sys.argv[2], sys.argv[3],
                      sys.argv[4] if len(sys.argv)>4 else "+0%",
                      sys.argv[5] if len(sys.argv)>5 else "+0Hz"))
