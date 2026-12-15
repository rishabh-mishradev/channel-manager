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
import urllib.error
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

# Hard limits
_MAX_FILE_SIZE = 256 * 1024  # 256KB
_MAX_JSON_SIZE = 256 * 1024
_MAX_TOKEN_LEN = 4096
_MAX_CLIENT_ID_LEN = 1024
_MAX_CLIENT_SECRET_LEN = 2048
_MAX_CODE_LEN = 8192
_MAX_STATE_LEN = 256
_MAX_PATH_LEN = 8192
_CALLBACK_TIMEOUT = 300  # default


def _is_blank_or_ws(value):
    """True if value is not a str, blank, or contains whitespace/CRLF."""
    return not isinstance(value, str) or not value.strip() or any(ch.isspace() for ch in value)


def _validate_channel(channel):
    if not isinstance(channel, str) or channel not in CHANNELS:
        raise SystemExit("Galat channel. Choice: snap, ramtech, editing.")


def _validate_refresh_token(token):
    if _is_blank_or_ws(token) or len(token) > _MAX_TOKEN_LEN:
        raise SystemExit("Refresh token galat hai — dobara chalao.")


def _validate_client_string(value, maxlen):
    if _is_blank_or_ws(value) or len(value) > maxlen:
        raise SystemExit("Client JSON invalid hai — sahi file do.")


def _validate_state(state):
    if _is_blank_or_ws(state) or len(state) > _MAX_STATE_LEN:
        raise SystemExit("State invalid hai.")


def _validate_redirect_uri(uri):
    """Must be exactly http://127.0.0.1:<port>/ with numeric port 0-65535."""
    import re
    m = re.fullmatch(r'http://127\.0\.0\.1:(\d+)/', uri)
    if not m:
        raise SystemExit("Redirect URI galat hai.")
    port = int(m.group(1))
    if port < 0 or port > 65535:
        raise SystemExit("Redirect URI port galat hai.")


def _validate_timeout(timeout):
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise SystemExit("Timeout galat hai.")
    if timeout < 1 or timeout > 3600:
        raise SystemExit("Timeout 1-3600 seconds hona chahiye.")


def _is_safe_file(path):
    """Return True if path is a regular non-symlink file under size cap."""
    try:
        lstat = path.lstat() if hasattr(path, 'lstat') else os.lstat(path)
    except OSError:
        return False
    import stat as statmod
    if not statmod.S_ISREG(lstat.st_mode) or os.path.islink(path):
        return False
    if lstat.st_size > _MAX_FILE_SIZE:
        return False
    return True


def secret_name(channel):
    if not isinstance(channel, str) or channel not in CHANNELS:
        raise SystemExit("Channel galat hai bhai — snap / ramtech / editing mein se chuno.")
    return "YT_REFRESH_" + channel.upper()


def find_client_json(explicit=None):
    """Client JSON dhoondho: pehle argument, phir Downloads."""
    if explicit:
        p = Path(explicit).expanduser()
        if not _is_safe_file(p):
            raise SystemExit("Client JSON nahi mili ya galat file hai.")
        return p
    downloads = Path.home() / "Downloads"
    candidates = []
    try:
        for p in downloads.glob("client_secret*.json"):
            if not _is_safe_file(p):
                continue
            try:
                mt = p.stat().st_mtime
            except OSError:
                continue
            candidates.append((mt, p))
    except OSError:
        pass
    if not candidates:
        raise SystemExit(
            "Downloads mein client_secret*.json nahi mili bhai.\n"
            "Google Cloud > Credentials > channel-manager-desktop se\n"
            "JSON download karo, ya path do: --client <file>"
        )
    # newest by mtime
    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[0][1]


def load_client(path):
    """Desktop client JSON padho — id/secret wapas, print kabhi nahi."""
    p = Path(path)
    if not _is_safe_file(p):
        raise SystemExit("Client JSON file invalid hai.")
    try:
        raw = p.read_bytes()
    except OSError:
        raise SystemExit("Client JSON nahi padh paye.")
    if len(raw) > _MAX_JSON_SIZE:
        raise SystemExit("Client JSON bahut badi hai.")
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        raise SystemExit("Client JSON malformed hai.")
    if not isinstance(data, dict):
        raise SystemExit("Client JSON object nahi hai.")
    info = data.get("installed") or data.get("web") or {}
    if not isinstance(info, dict):
        raise SystemExit("Client JSON mein installed/web galat hai.")
    client_id = info.get("client_id")
    client_secret = info.get("client_secret")
    _validate_client_string(client_id, _MAX_CLIENT_ID_LEN)
    _validate_client_string(client_secret, _MAX_CLIENT_SECRET_LEN)
    return client_id, client_secret


def build_auth_url(client_id, redirect_uri, state):
    _validate_client_string(client_id, _MAX_CLIENT_ID_LEN)
    _validate_state(state)
    _validate_redirect_uri(redirect_uri)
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
        # Only accept exactly '/' path; others 404 & do not record
        if len(self.path) > _MAX_PATH_LEN:
            self._send_404()
            return
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != '/':
            self._send_404()
            return
        query = urllib.parse.parse_qs(parsed.query)
        # first value each
        res = {k: v[0] for k, v in query.items() if v}
        # cap total length of keys/values to avoid memory abuse
        if len(str(res)) > _MAX_PATH_LEN:
            self._send_404()
            return
        _CallbackHandler.result = res
        # HTML never echoes code/error values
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

    def _send_404(self):
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"<h2>404 Not Found</h2>")

    def log_message(self, *args):  # URL mein code hota hai — log kabhi nahi
        pass


def wait_for_code(state, timeout=300):
    """Loopback server kholo, browser se code lo. (code, redirect_uri)"""
    _validate_state(state)
    _validate_timeout(timeout)
    _CallbackHandler.result = {}  # clear stale
    server = HTTPServer(("127.0.0.1", 0), _CallbackHandler)
    port = server.server_address[1]
    redirect_uri = f"http://127.0.0.1:{port}/"
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    return redirect_uri, server, thread


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def exchange_code(client_id, client_secret, code, redirect_uri):
    """Code -> refresh token (purana API barkarar). Print kabhi nahi."""
    return exchange_code_full(client_id, client_secret, code,
                              redirect_uri)[0]


def exchange_code_full(client_id, client_secret, code, redirect_uri):
    """Code -> (refresh, access_token, granted_scope). batch15 identity
    jaanch ke liye access/scope chahiye; koi token print kabhi nahi."""
    _validate_client_string(client_id, _MAX_CLIENT_ID_LEN)
    _validate_client_string(client_secret, _MAX_CLIENT_SECRET_LEN)
    if _is_blank_or_ws(code) or len(code) > _MAX_CODE_LEN:
        raise SystemExit("Code invalid hai.")
    _validate_redirect_uri(redirect_uri)
    payload = urllib.parse.urlencode({
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": redirect_uri,
    }).encode()
    req = urllib.request.Request(TOKEN_URL, data=payload)
    # Install a no-redirect opener temporarily to avoid leaking secret to other hosts
    _orig_opener = urllib.request._opener
    try:
        no_redirect_opener = urllib.request.build_opener(_NoRedirect)
        urllib.request.install_opener(no_redirect_opener)
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read(64 * 1024 + 1)  # cap to 64KB + 1 to detect oversize
            if len(raw) > 64 * 1024:
                raise SystemExit("Token response bahut badi hai.")
            data = json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError:
        raise SystemExit("Token nahi mila. Dobara chalao bhai.")
    except urllib.error.URLError:
        raise SystemExit("Network error hua. Dobara chalao bhai.")
    except Exception:
        raise SystemExit("Token exchange fail hua. Dobara chalao bhai.")
    finally:
        urllib.request.install_opener(_orig_opener) if _orig_opener else None
    if not isinstance(data, dict):
        raise SystemExit("Token response galat hai.")
    refresh = data.get("refresh_token")
    _validate_refresh_token(refresh)
    access = data.get("access_token")
    if _is_blank_or_ws(access) or len(access) > _MAX_TOKEN_LEN:
        raise SystemExit("Access token galat hai — identity jaanch band, "
                         "kuch store nahi hua.")
    scope = data.get("scope")
    if not isinstance(scope, str) or not scope.strip() or len(scope) > 4096:
        raise SystemExit("Granted scope nahi mila — kuch store nahi hua.")
    return refresh, access, scope


def store_token(channel, refresh_token):
    """Token surakshit jagah: gh CLI secret, warna local file."""
    _validate_channel(channel)
    _validate_refresh_token(refresh_token)
    name = secret_name(channel)
    gh = shutil.which("gh")
    if gh:
        try:
            proc = subprocess.run(
                [gh, "secret", "set", name, "--repo", REPO],
                input=refresh_token, text=True, capture_output=True,
                timeout=60,
            )
            if proc.returncode == 0:
                print(f"Ho gaya! GitHub Secret {name} set ho gaya ({REPO}).")
                print("Token kahin print/save nahi hua. Agla channel chalao.")
                return
            print("gh CLI se secret set nahi hua, local file wala raasta le raha hoon.")
        except (subprocess.TimeoutExpired, OSError):
            print("gh CLI stop ho gaya, local file wala raasta le raha hoon.")
    out = Path.cwd() / f"yt_refresh_{channel}.txt"
    # refuse symlink
    if out.is_symlink():
        raise SystemExit("Local file symlink hai — suraksha ke liye rok diya.")
    # open with O_NOFOLLOW if available, create with 0600
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        fd = os.open(str(out), flags, 0o600)
        try:
            os.fchmod(fd, 0o600) if hasattr(os, "fchmod") else None
            os.ftruncate(fd, 0)
            os.write(fd, refresh_token.encode("utf-8"))
        finally:
            os.close(fd)
    except OSError:
        raise SystemExit("Local file nahi likh paye.")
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
    parser.add_argument("--expect-channel-id", default=None,
                        help="pakka channel-id (UC...) — milan na ho toh "
                             "token store nahi hoga")
    parser.add_argument("--identity-record", default=None,
                        help="non-secret identity record JSON ka path "
                             "(na do toh sirf screen par dikhega)")
    args = parser.parse_args(argv)

    _validate_channel(args.channel)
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
    try:
        opened = webbrowser.open(url)
        if not opened:
            server.server_close()
            raise SystemExit("Browser nahi khula. Dobara chalao bhai.")
    except Exception:
        server.server_close()
        raise SystemExit("Browser nahi khula. Dobara chalao bhai.")
    try:
        thread.join(timeout=300)
    finally:
        server.server_close()

    result = _CallbackHandler.result
    if not result:
        raise SystemExit("5 minute mein login pura nahi hua. Dobara chalao bhai.")
    # use compare_digest for state to avoid timing attacks
    try:
        if not secrets.compare_digest(result.get("state", ""), state):
            raise SystemExit("State match nahi hua — suraksha ke liye rok diya. Dobara chalao.")
    except TypeError:
        raise SystemExit("State invalid hai.")
    if "error" in result:
        raise SystemExit("Google ne mana kiya. Dobara chalao bhai.")

    code = result.get("code")
    if not code:
        raise SystemExit("Code nahi mila. Dobara chalao bhai.")

    refresh, access, granted = exchange_code_full(
        client_id, client_secret, code, redirect_uri)
    # batch15: store se PEHLE scope + asal channel identity jaanch.
    # Galat Gmail = token galat secret mein chup-chaap, ye rok hai.
    try:
        import yt_channel_identity as _ident
    except ImportError:
        from pipeline import yt_channel_identity as _ident
    _scope = _ident.verify_granted_scopes(granted)
    if not _scope.get("ok"):
        raise SystemExit("Granted scope adhoora hai (missing: "
                         + ", ".join(_scope.get("missing") or [])
                         + ") — kuch store nahi hua.")
    _parsed = _ident.fetch_my_channel(access)
    _decision = _ident.identity_decision(
        args.channel, _parsed,
        expected_channel_id=args.expect_channel_id,
        owner_confirmed=False)
    if _decision.get("action") == "confirm_required":
        print(f"\nLogin wala channel: {_parsed.get('title')} "
              f"({_parsed.get('channel_id')})")
        print(f"Umeed wala channel: {CHANNELS[args.channel]}")
        _ans = input("Yahi sahi channel hai? 'haan' likho tabhi token "
                     "store hoga: ").strip().lower()
        _decision = _ident.identity_decision(
            args.channel, _parsed, expected_channel_id=None,
            owner_confirmed=(_ans == "haan"))
    if not _decision.get("ok"):
        raise SystemExit("Channel identity jaanch fail ("
                         + str(_decision.get("reason") or _decision.get("action"))
                         + ") — kuch store nahi hua.")
    import datetime as _dt
    _record = _ident.issued_record(
        args.channel, _parsed["channel_id"], _parsed.get("title") or "",
        granted, _dt.datetime.now(_dt.timezone.utc).isoformat())
    print("Identity pakki: " + json.dumps(_record, ensure_ascii=False))
    if args.identity_record:
        _rp = Path(args.identity_record)
        if _rp.is_symlink():
            raise SystemExit("Identity record path symlink hai — rok diya.")
        _flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
        if hasattr(os, "O_NOFOLLOW"):
            _flags |= os.O_NOFOLLOW
        _fd = os.open(str(_rp), _flags, 0o600)
        try:
            os.fchmod(_fd, 0o600) if hasattr(os, "fchmod") else None
            os.write(_fd, (json.dumps(_record, ensure_ascii=False,
                                      indent=2) + "\n").encode("utf-8"))
        finally:
            os.close(_fd)
    store_token(args.channel, refresh)
    return 0


if __name__ == "__main__":
    sys.exit(main())
