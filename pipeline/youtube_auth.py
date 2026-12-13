"""YouTube OAuth — ek baar ka login, refresh token GitHub Secret mein.

Kaam: Desktop OAuth (loopback) flow se channel ka refresh token lena.
Sirf Python stdlib (urllib + http.server) — koi pip install nahi.

Chalana (laptop par, channel wali Gmail se browser login rakho):
    python pipeline/youtube_auth.py snap
    python pipeline/youtube_auth.py ramtech
    python pipeline/youtube_auth.py editing
    python pipeline/youtube_auth.py snap --client "C:\\path\\client_secret.json"

Client JSON: argument na do toh Downloads folder mein
client_secret*.json khud dhoondhega (Google Cloud se download wali file).

Suraksha niyam (kabhi nahi tootenge):
- Refresh token screen/chat/log mein KABHI print nahi hota.
- gh CLI mila toh token seedha GitHub Secret YT_REFRESH_<CHANNEL>
  mein jata hai (stdin se, command-line par nahi).
- gh na mile toh token ek local file (yt_refresh_<channel>.txt)
  mein likhta hai — GitHub form mein paste karke file DELETE kar do.
- Client secret bhi print nahi hota.
"""
import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",  # comment reply/manage
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
CHANNELS = {
    "snap": "SnapBakchod (snapbakchod@gmail.com)",
    "ramtech": "RamTech Labs (ramtechlabsupport@gmail.com)",
    "editing": "FrameWala Editing (framewala.editing@gmail.com)",
}
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REPO = "rishabh-mishradev/channel-manager"


def secret_name(channel):
    return "YT_REFRESH_" + channel.upper()


def find_client_json(explicit=None):
    """Client JSON dhoondho: pehle argument, phir Downloads."""
    if explicit:
        p = Path(explicit).expanduser()
        if not p.is_file():
            raise SystemExit(f"Client JSON nahi mili: {p}")
        return p
    downloads = Path.home() / "Downloads"
    candidates = sorted(
        downloads.glob("client_secret*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        raise SystemExit(
            "Downloads mein client_secret*.json nahi mili bhai.\n"
            "Google Cloud > Credentials > channel-manager-desktop se\n"
            "JSON download karo, ya path do: --client <file>"
        )
    return candidates[0]


def load_client(path):
    """Desktop client JSON padho — id/secret wapas, print kabhi nahi."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    info = data.get("installed") or data.get("web") or {}
    client_id = info.get("client_id")
    client_secret = info.get("client_secret")
    if not client_id or not client_secret:
        raise SystemExit("Client JSON mein client_id/secret nahi mila — galat file hai?")
    return client_id, client_secret


def build_auth_url(client_id, redirect_uri, state):
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",      # refresh token ke liye zaroori
        "prompt": "consent",           # har baar refresh token pakka mile
        "state": state,
    }
    return AUTH_URL + "?" + urllib.parse.urlencode(params)


class _CallbackHandler(BaseHTTPRequestHandler):
    result = {}

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        _CallbackHandler.result = {k: v[0] for k, v in query.items()}
        ok = "code" in _CallbackHandler.result
        body = (
            "<h2>Ho gaya bhai!</h2><p>Ab ye tab band kar do, "
            "terminal par wapas jao.</p>" if ok else
            "<h2>Login pura nahi hua.</h2><p>Terminal par error dekho, "
            "phir dobara chalao.</p>"
        )
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body.encode("utf-8"))

    def log_message(self, *args):  # URL mein code hota hai — log kabhi nahi
        pass


def wait_for_code(state, timeout=300):
    """Loopback server kholo, browser se code lo. (code, redirect_uri)"""
    server = HTTPServer(("127.0.0.1", 0), _CallbackHandler)
    port = server.server_address[1]
    redirect_uri = f"http://127.0.0.1:{port}/"
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    return redirect_uri, server, thread


def exchange_code(client_id, client_secret, code, redirect_uri):
    """Code -> token. Refresh token wapas; print kabhi nahi."""
    payload = urllib.parse.urlencode({
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": redirect_uri,
    }).encode()
    req = urllib.request.Request(TOKEN_URL, data=payload)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        # Body mein token nahi hota, sirf error naam — wahi dikhao
        try:
            err = json.loads(e.read().decode("utf-8")).get("error", e.code)
        except Exception:
            err = e.code
        raise SystemExit(f"Token nahi mila (error: {err}). Dobara chalao bhai.")
    refresh = data.get("refresh_token")
    if not refresh:
        raise SystemExit(
            "Refresh token nahi aaya. Google Account > Security > "
            "Third-party access mein 'Channel Manager' hata kar dobara chalao."
        )
    return refresh


def store_token(channel, refresh_token):
    """Token surakshit jagah: gh CLI secret, warna local file."""
    name = secret_name(channel)
    gh = shutil.which("gh")
    if gh:
        proc = subprocess.run(
            [gh, "secret", "set", name, "--repo", REPO],
            input=refresh_token, text=True, capture_output=True,
        )
        if proc.returncode == 0:
            print(f"Ho gaya! GitHub Secret {name} set ho gaya ({REPO}).")
            print("Token kahin print/save nahi hua. Agla channel chalao.")
            return
        print("gh CLI se secret set nahi hua, local file wala raasta le raha hoon.")
    out = Path.cwd() / f"yt_refresh_{channel}.txt"
    out.write_text(refresh_token, encoding="utf-8")
    try:
        os.chmod(out, 0o600)
    except OSError:
        pass
    print(f"\nToken is file mein likha hai: {out}")
    print("Ab ye kadam karo bhai:")
    print(f"  1. GitHub kholo: https://github.com/{REPO}/settings/secrets/actions/new")
    print(f"  2. Name mein likho: {name}")
    print("  3. File kholo, andar ka token copy karke Secret dabbe mein paste karo")
    print("  4. Add secret dabao")
    print(f"  5. Phir ye file DELETE kar do: {out.name}")
    print("Token chat mein kabhi mat bhejna.")


def main(argv=None):
    parser = argparse.ArgumentParser(description="YouTube channel OAuth login")
    parser.add_argument("channel", choices=sorted(CHANNELS),
                        help="snap / ramtech / editing")
    parser.add_argument("--client", help="client_secret JSON ka path (na do toh Downloads se dhoondhega)")
    parser.add_argument("--dry-run", action="store_true",
                        help="sirf jaanch — browser/login nahi khulega")
    args = parser.parse_args(argv)

    client_path = find_client_json(args.client)
    client_id, client_secret = load_client(client_path)
    print(f"Channel: {CHANNELS[args.channel]}")
    print(f"Client JSON: {client_path.name}")
    print(f"Secret naam hoga: {secret_name(args.channel)}")

    if args.dry_run:
        url = build_auth_url(client_id, "http://127.0.0.1:0/", "dry")
        print("Dry-run theek hai — scopes:", ", ".join(s.rsplit('/', 1)[-1] for s in SCOPES))
        print("Auth URL banta hai (client_id chhupa rakha hai).")
        return 0

    state = secrets.token_urlsafe(16)
    redirect_uri, server, thread = wait_for_code(state)
    url = build_auth_url(client_id, redirect_uri, state)
    print("\nBrowser khul raha hai — channel wali Gmail se login karke Allow dabao.")
    print("Dhyaan: sahi Gmail chuno, galat account = galat channel jud jayega.")
    webbrowser.open(url)
    thread.join(timeout=300)
    server.server_close()

    result = _CallbackHandler.result
    if not result:
        raise SystemExit("5 minute mein login pura nahi hua. Dobara chalao bhai.")
    if result.get("state") != state:
        raise SystemExit("State match nahi hua — suraksha ke liye rok diya. Dobara chalao.")
    if "error" in result:
        raise SystemExit(f"Google ne mana kiya: {result['error']}. Dobara chalao bhai.")

    refresh = exchange_code(client_id, client_secret, result["code"], redirect_uri)
    store_token(args.channel, refresh)
    return 0


if __name__ == "__main__":
    sys.exit(main())
