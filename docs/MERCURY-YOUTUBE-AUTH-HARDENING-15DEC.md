# Mercury draft — youtube_auth semantic hardening (15 Dec 2026)

Status: DRAFT ONLY, asal pipeline apply NAHI hua. Naye cycle ka 4th unapplied draft (3 pehle + ye); 10 par ya repeat par apply lane chalegi.
Mercury rounds (low, max 65536, ek-ek call): R1 22,933 token, corrected R2 (test filename fix) 8,009 token, kul 30,942 token.
Overlay jaanch (offline /tmp, asal pipeline untouched): naya test 30/30 PASS (R1 29/30, hardlink test mein galat filename tha, code sahi tha); maujooda test_posting_apply_batch3 asal code par 27/27 PASS.
Apply lane note: poora replacement file hai — splice mein CHANNELS/SCOPES, identity-before-store source order (fetch_my_channel < store_token), dry-run port placeholder jaanchna; PKCE verifier/challenge asal Google login par NOT VERIFIED.

---

# Hardened Replacement for pipeline/youtube_auth.py

## 1. Gap Summary

The original `pipeline/youtube_auth.py` has the following security and correctness gaps (verified by probing the real code):

- **No PKCE** – `build_auth_url` does not include `code_challenge`; `exchange_code_full` does not send `code_verifier`. This makes the OAuth flow vulnerable to authorization code interception.
- **Weak input validation** – Refresh token, client_id, client_secret, code, state, and access token accept control characters (e.g. `\x00`), bidirectional Unicode (U+202E), non-ASCII characters, and whitespace.
- **Redirect URI port validation is broken** – Port `0` and leading-zero ports like `00080` are accepted. Port must be 1–65535 with no leading zeros.
- **`load_client` issues**:
  - UTF-8 BOM JSON fails to parse (only `utf-8` used).
  - Duplicate JSON keys silently last-wins (e.g. `client_id` good→evil).
  - `data.get("installed") or data.get("web")` falls through when `installed` is empty/malformed, silently using `web`.
  - Web client with non-loopback `redirect_uris` is accepted.
- **Callback is single-shot** – `wait_for_code` runs `server.handle_request()` once. A favicon.ico request or any junk request to `/` consumes the callback, leaving the login stuck. Also, duplicate query parameters are silently first-wins.
- **`exchange_code_full` installs a global opener** – If the original opener was `None`, the no-redirect opener remains installed globally, causing race conditions and side effects. Also, `token_type` is never checked and `expires_in` is ignored.
- **`store_token` local-file write is unsafe** – Single `os.write` may partial-write, no `fsync`, and existing hardlinks (nlink>1) would be truncated.
- **`main` validates `--expect-channel-id` too late** – It is checked only after full login+exchange, not before opening the browser.
- **Identity record is written before token storage** – If `store_token` fails, the record falsely claims an issued token.

## 2. Replacement Code for `pipeline/youtube_auth.py`

```python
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
import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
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
_MAX_CALLBACK_REQUESTS = 50
_PKCE_VERIFIER_LEN = 64  # bytes -> 86 chars base64url
_PKCE_CHALLENGE_LEN = 43  # S256 base64url without padding


def _is_blank_or_ws(value):
    """True if value is not a str, blank, or contains whitespace/CRLF."""
    return not isinstance(value, str) or not value.strip() or any(ch.isspace() for ch in value)


def _validate_printable_ascii(value, maxlen, label):
    """Require non-empty printable ASCII (33-126), no whitespace, no control, no DEL."""
    if not isinstance(value, str) or not value:
        raise SystemExit(f"{label} galat hai.")
    if len(value) > maxlen:
        raise SystemExit(f"{label} bahut lamba hai.")
    for ch in value:
        o = ord(ch)
        if o < 33 or o > 126:  # printable ASCII only
            raise SystemExit(f"{label} mein galat character hai.")
    # no whitespace (space, tab, newline, etc.)
    if any(ch.isspace() for ch in value):
        raise SystemExit(f"{label} mein whitespace nahi ho sakta.")


def _validate_channel(channel):
    if not isinstance(channel, str) or channel not in CHANNELS:
        raise SystemExit("Galat channel. Choice: snap, ramtech, editing.")


def _validate_refresh_token(token):
    _validate_printable_ascii(token, _MAX_TOKEN_LEN, "Refresh token")


def _validate_client_string(value, maxlen):
    _validate_printable_ascii(value, maxlen, "Client string")


def _validate_state(state):
    _validate_printable_ascii(state, _MAX_STATE_LEN, "State")


def _validate_code(code):
    _validate_printable_ascii(code, _MAX_CODE_LEN, "Code")


def _validate_access_token(access):
    _validate_printable_ascii(access, _MAX_TOKEN_LEN, "Access token")


def _validate_pkce_verifier(verifier):
    """PKCE verifier: 43-128 chars, unreserved ASCII (A-Za-z0-9-._~)."""
    if not isinstance(verifier, str) or not verifier:
        raise SystemExit("PKCE verifier galat hai.")
    if len(verifier) < 43 or len(verifier) > 128:
        raise SystemExit("PKCE verifier length 43-128 honi chahiye.")
    if not re.fullmatch(r'[A-Za-z0-9\-._~]+', verifier):
        raise SystemExit("PKCE verifier mein galat character hai.")


def _validate_pkce_challenge(challenge):
    """PKCE challenge (S256): base64url without padding, length 43."""
    if not isinstance(challenge, str) or not challenge:
        raise SystemExit("PKCE challenge galat hai.")
    if len(challenge) != _PKCE_CHALLENGE_LEN:
        raise SystemExit("PKCE challenge length 43 honi chahiye.")
    if not re.fullmatch(r'[A-Za-z0-9_-]+', challenge):
        raise SystemExit("PKCE challenge mein galat character hai.")


def _validate_redirect_uri(uri):
    """Must be exactly http://127.0.0.1:<port>/ with port 1-65535, no leading zeros."""
    m = re.fullmatch(r'http://127\.0\.0\.1:(\d+)/', uri)
    if not m:
        raise SystemExit("Redirect URI galat hai.")
    port_str = m.group(1)
    if len(port_str) > 1 and port_str[0] == '0':
        raise SystemExit("Redirect URI port mein leading zero nahi ho sakta.")
    port = int(port_str)
    if port < 1 or port > 65535:
        raise SystemExit("Redirect URI port 1-65535 hona chahiye.")


def _is_loopback_uri(uri):
    """Return True if uri is a valid loopback URI (127.0.0.1 or localhost) with optional port and path."""
    if not isinstance(uri, str):
        return False
    m = re.fullmatch(r'http://(127\.0\.0\.1|localhost)(:\d+)?(/.*)?', uri)
    if not m:
        return False
    port_str = m.group(2)
    if port_str:
        port_str = port_str[1:]  # remove ':'
        if len(port_str) > 1 and port_str[0] == '0':
            return False
        port = int(port_str)
        if port < 1 or port > 65535:
            return False
    return True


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


def _reject_duplicate_keys(pairs):
    """object_pairs_hook: reject duplicate keys at any level."""
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError(f"Duplicate key: {k}")
        d[k] = v
    return d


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
        # utf-8-sig handles BOM
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_reject_duplicate_keys)
    except Exception:
        raise SystemExit("Client JSON malformed hai.")
    if not isinstance(data, dict):
        raise SystemExit("Client JSON object nahi hai.")

    # Determine which type to use
    if "installed" in data:
        info = data["installed"]
        if not isinstance(info, dict):
            raise SystemExit("Client JSON mein installed galat hai.")
    elif "web" in data:
        info = data["web"]
        if not isinstance(info, dict):
            raise SystemExit("Client JSON mein web galat hai.")
        # web type requires redirect_uris with at least one loopback entry
        redirect_uris = info.get("redirect_uris")
        if not isinstance(redirect_uris, list) or not redirect_uris:
            raise SystemExit("Web client ke liye redirect_uris zaroori hai.")
        for uri in redirect_uris:
            if not isinstance(uri, str) or not _is_loopback_uri(uri):
                raise SystemExit("Web client ka redirect_uri loopback nahi hai.")
    else:
        raise SystemExit("Client JSON mein installed/web dono nahi hai.")

    # If redirect_uris present in installed, also validate loopback
    redirect_uris = info.get("redirect_uris")
    if redirect_uris is not None:
        if not isinstance(redirect_uris, list):
            raise SystemExit("redirect_uris list honi chahiye.")
        for uri in redirect_uris:
            if not isinstance(uri, str) or not _is_loopback_uri(uri):
                raise SystemExit("redirect_uri loopback nahi hai.")

    client_id = info.get("client_id")
    client_secret = info.get("client_secret")
    _validate_client_string(client_id, _MAX_CLIENT_ID_LEN)
    _validate_client_string(client_secret, _MAX_CLIENT_SECRET_LEN)
    return client_id, client_secret


def build_auth_url(client_id, redirect_uri, state, code_challenge=None):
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
    if code_challenge is not None:
        _validate_pkce_challenge(code_challenge)
        params["code_challenge"] = code_challenge
        params["code_challenge_method"] = "S256"
    return AUTH_URL + "?" + urllib.parse.urlencode(params)


class _CallbackState:
    """Shared state between handler and wait_for_code loop."""
    def __init__(self, expected_state, deadline):
        self.expected_state = expected_state
        self.deadline = deadline
        self.result = None          # dict when valid callback
        self.done = False
        self.request_count = 0
        self.max_requests = _MAX_CALLBACK_REQUESTS


class _CallbackHandler(BaseHTTPRequestHandler):
    # state will be set on server instance
    def do_GET(self):
        state = self.server.state
        state.request_count += 1
        if state.request_count > state.max_requests:
            self._send_404()
            return
        if time.time() > state.deadline:
            self._send_404()
            return

        if len(self.path) > _MAX_PATH_LEN:
            self._send_404()
            return
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != '/':
            self._send_404()
            return

        # Parse query, detect duplicates
        pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        seen = set()
        query = {}
        for k, v in pairs:
            if k in seen:
                self._send_400()
                return
            seen.add(k)
            query[k] = v

        # Must have exactly one state matching expected
        state_val = query.get("state")
        if state_val is None or not isinstance(state_val, str):
            self._send_400()
            return
        try:
            if not secrets.compare_digest(state_val, state.expected_state):
                self._send_400()
                return
        except TypeError:
            self._send_400()
            return

        # Must have code xor error
        has_code = "code" in query
        has_error = "error" in query
        if has_code == has_error:  # both or neither
            self._send_400()
            return

        # Valid callback
        state.result = query
        state.done = True
        ok = has_code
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

    def _send_400(self):
        self.send_response(400)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"<h2>400 Bad Request</h2>")

    def log_message(self, *args):  # URL mein code hota hai — log kabhi nahi
        pass


def wait_for_code(state, timeout=300):
    """Loopback server kholo, browser se code lo. (code, redirect_uri)"""
    _validate_state(state)
    _validate_timeout(timeout)
    deadline = time.time() + timeout
    server = HTTPServer(("127.0.0.1", 0), _CallbackHandler)
    server.state = _CallbackState(state, deadline)
    server.timeout = 1.0  # periodic check
    port = server.server_address[1]
    redirect_uri = f"http://127.0.0.1:{port}/"

    def _serve_loop():
        try:
            while not server.state.done and time.time() < deadline:
                server.handle_request()
        finally:
            server.server_close()

    thread = threading.Thread(target=_serve_loop, daemon=True)
    thread.start()
    return redirect_uri, server, thread


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def exchange_code(client_id, client_secret, code, redirect_uri, code_verifier=None):
    """Code -> refresh token (purana API barkarar). Print kabhi nahi."""
    return exchange_code_full(client_id, client_secret, code,
                              redirect_uri, code_verifier=code_verifier)[0]


def exchange_code_full(client_id, client_secret, code, redirect_uri, code_verifier=None):
    """Code -> (refresh, access_token, granted_scope). batch15 identity
    jaanch ke liye access/scope chahiye; koi token print kabhi nahi."""
    _validate_client_string(client_id, _MAX_CLIENT_ID_LEN)
    _validate_client_string(client_secret, _MAX_CLIENT_SECRET_LEN)
    _validate_code(code)
    _validate_redirect_uri(redirect_uri)
    if code_verifier is not None:
        _validate_pkce_verifier(code_verifier)

    payload_dict = {
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": redirect_uri,
    }
    if code_verifier is not None:
        payload_dict["code_verifier"] = code_verifier
    payload = urllib.parse.urlencode(payload_dict).encode()

    req = urllib.request.Request(TOKEN_URL, data=payload)
    # Use a local opener; never touch global opener
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=30) as resp:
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

    if not isinstance(data, dict):
        raise SystemExit("Token response galat hai.")

    # Validate token_type (required, Bearer case-insensitive)
    token_type = data.get("token_type")
    if not isinstance(token_type, str) or token_type.lower() != "bearer":
        raise SystemExit("Token type Bearer nahi hai.")

    # Validate expires_in if present
    if "expires_in" in data:
        expires_in = data["expires_in"]
        if isinstance(expires_in, bool) or not isinstance(expires_in, int) or expires_in <= 0:
            raise SystemExit("expires_in galat hai.")

    refresh = data.get("refresh_token")
    _validate_refresh_token(refresh)
    access = data.get("access_token")
    _validate_access_token(access)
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

    # Refuse symlink
    if out.is_symlink():
        raise SystemExit("Local file symlink hai — suraksha ke liye rok diya.")

    # Refuse existing hardlink (nlink > 1)
    if out.exists():
        try:
            st = out.stat()
            if st.st_nlink > 1:
                raise SystemExit("Local file ke multiple hardlinks hain — rok diya.")
        except OSError:
            raise SystemExit("Local file stat nahi ho paya.")

    # Open with O_NOFOLLOW if available, create with 0600
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        fd = os.open(str(out), flags, 0o600)
        try:
            if hasattr(os, "fchmod"):
                os.fchmod(fd, 0o600)
            data = refresh_token.encode("utf-8")
            # Write loop until all bytes written
            view = memoryview(data)
            while view:
                written = os.write(fd, view)
                if written == 0:
                    raise OSError("Short write")
                view = view[written:]
            os.fsync(fd)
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

    # Validate expect-channel-id early, before browser opens
    if args.expect_channel_id is not None:
        if not re.fullmatch(r'UC[A-Za-z0-9_-]{22}', args.expect_channel_id):
            raise SystemExit("--expect-channel-id format galat hai (UC...).")

    client_path = find_client_json(args.client)
    client_id, client_secret = load_client(client_path)
    print(f"Channel: {CHANNELS[args.channel]}")
    print(f"Client JSON: {client_path.name}")
    print(f"Secret naam hoga: {secret_name(args.channel)}")

    if args.dry_run:
        # Use a valid placeholder port (not 0)
        url = build_auth_url(client_id, "http://127.0.0.1:8080/", "dry")
        print("Dry-run theek hai — scopes:", ", ".join(s.rsplit('/', 1)[-1] for s in SCOPES))
        print("Auth URL banta hai (client_id chhupa rakha hai).")
        return 0

    state = secrets.token_urlsafe(16)
    redirect_uri, server, thread = wait_for_code(state)
    # Generate PKCE verifier and challenge
    verifier = secrets.token_urlsafe(_PKCE_VERIFIER_LEN)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).rstrip(b'=').decode()
    url = build_auth_url(client_id, redirect_uri, state, code_challenge=challenge)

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

    result = server.state.result if hasattr(server, 'state') else None
    if not result:
        raise SystemExit("5 minute mein login pura nahi hua. Dobara chalao bhai.")

    # state already validated in handler, but double-check
    if "error" in result:
        raise SystemExit("Google ne mana kiya. Dobara chalao bhai.")
    code = result.get("code")
    if not code:
        raise SystemExit("Code nahi mila. Dobara chalao bhai.")

    refresh, access, granted = exchange_code_full(
        client_id, client_secret, code, redirect_uri,
        code_verifier=verifier)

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

    # Store token FIRST
    store_token(args.channel, refresh)

    # Then write identity record
    import datetime as _dt
    _record = _ident.issued_record(
        args.channel, _parsed["channel_id"], _parsed.get("title") or "",
        granted, _dt.datetime.now(_dt.timezone.utc).isoformat())
    print("Identity pakki: " + json.dumps(_record, ensure_ascii=False))

    if args.identity_record:
        _rp = Path(args.identity_record)
        if _rp.is_symlink():
            print("Warning: identity record path symlink hai — record nahi likha.")
        else:
            _flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
            if hasattr(os, "O_NOFOLLOW"):
                _flags |= os.O_NOFOLLOW
            try:
                _fd = os.open(str(_rp), _flags, 0o600)
                try:
                    if hasattr(os, "fchmod"):
                        os.fchmod(_fd, 0o600)
                    _data = (json.dumps(_record, ensure_ascii=False,
                                        indent=2) + "\n").encode("utf-8")
                    _view = memoryview(_data)
                    while _view:
                        _written = os.write(_fd, _view)
                        if _written == 0:
                            raise OSError("Short write")
                        _view = _view[_written:]
                    os.fsync(_fd)
                finally:
                    os.close(_fd)
            except OSError:
                print("Warning: identity record nahi likh paye, par token store ho chuka hai.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

## 3. New Test File: `pipeline/tests/test_youtube_auth_hardening_15dec.py`

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Standalone tests for hardened youtube_auth.py.
Run from repo root OR pipeline dir:
    python3 pipeline/tests/test_youtube_auth_hardening_15dec.py
    python3 tests/test_youtube_auth_hardening_15dec.py   (from pipeline/)
"""
import os
import sys
import unittest
from unittest import mock
import tempfile
import shutil
import json
import base64
import hashlib
import threading
import time
import urllib.request
import urllib.error
from pathlib import Path

# Ensure pipeline dir is on sys.path
_PIPELINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PIPELINE_DIR not in sys.path:
    sys.path.insert(0, _PIPELINE_DIR)

import youtube_auth as ya


class TestValidation(unittest.TestCase):
    def test_refresh_token_rejects_control_and_bidi(self):
        for bad in ["abc\x00def", "\x1b[31m", "a\u202Eb", "café", "with space"]:
            with self.assertRaises(SystemExit):
                ya._validate_refresh_token(bad)

    def test_refresh_token_accepts_printable_ascii(self):
        ya._validate_refresh_token("AbC123-_~")

    def test_client_string_rejects_bad(self):
        for bad in ["", "a b", "a\tb", "a\x7f", "é"]:
            with self.assertRaises(SystemExit):
                ya._validate_client_string(bad, 100)

    def test_code_rejects_bad(self):
        for bad in ["", "a\nb", "a\u202e", "x" * 9000]:
            with self.assertRaises(SystemExit):
                ya._validate_code(bad)

    def test_state_rejects_bad(self):
        for bad in ["", "a b", "a\x00", "a" * 300]:
            with self.assertRaises(SystemExit):
                ya._validate_state(bad)

    def test_access_token_rejects_bad(self):
        for bad in ["", "a b", "a\x00", "a" * 5000]:
            with self.assertRaises(SystemExit):
                ya._validate_access_token(bad)

    def test_redirect_uri_port_validation(self):
        for bad in ["http://127.0.0.1:0/", "http://127.0.0.1:00080/",
                    "http://127.0.0.1:65536/", "http://127.0.0.1:abc/",
                    "http://localhost:8080/"]:
            with self.assertRaises(SystemExit):
                ya._validate_redirect_uri(bad)
        ya._validate_redirect_uri("http://127.0.0.1:8080/")

    def test_loopback_uri(self):
        self.assertTrue(ya._is_loopback_uri("http://127.0.0.1:8080/"))
        self.assertTrue(ya._is_loopback_uri("http://localhost:8080/callback"))
        self.assertTrue(ya._is_loopback_uri("http://127.0.0.1/"))
        self.assertFalse(ya._is_loopback_uri("http://evil.com/cb"))
        self.assertFalse(ya._is_loopback_uri("http://127.0.0.1:0/"))
        self.assertFalse(ya._is_loopback_uri("http://127.0.0.1:00080/"))


class TestPKCE(unittest.TestCase):
    def test_build_auth_url_includes_challenge(self):
        challenge = base64.urlsafe_b64encode(hashlib.sha256(b"verifier").digest()).rstrip(b'=').decode()
        url = ya.build_auth_url("client123", "http://127.0.0.1:8080/", "state", code_challenge=challenge)
        self.assertIn("code_challenge=" + challenge, url)
        self.assertIn("code_challenge_method=S256", url)

    def test_build_auth_url_no_challenge(self):
        url = ya.build_auth_url("client123", "http://127.0.0.1:8080/", "state")
        self.assertNotIn("code_challenge", url)

    def test_exchange_code_full_includes_verifier(self):
        with mock.patch.object(ya.urllib.request, 'build_opener') as mock_build:
            mock_opener = mock.MagicMock()
            mock_build.return_value = mock_opener
            mock_resp = mock.MagicMock()
            mock_resp.read.return_value = json.dumps({
                "refresh_token": "rt",
                "access_token": "at",
                "token_type": "Bearer",
                "expires_in": 3600,
                "scope": "scope1"
            }).encode()
            mock_opener.open.return_value.__enter__.return_value = mock_resp
            ya.exchange_code_full("cid", "csec", "code", "http://127.0.0.1:8080/",
                                  code_verifier="A" * 43)
            # Check that payload includes code_verifier
            call_args = mock_opener.open.call_args
            req = call_args[0][0]
            data = req.data.decode()
            self.assertIn("code_verifier=" + "A" * 43, data)

    def test_exchange_code_full_rejects_bad_verifier(self):
        with self.assertRaises(SystemExit):
            ya.exchange_code_full("cid", "csec", "code", "http://127.0.0.1:8080/",
                                  code_verifier="short")


class TestLoadClient(unittest.TestCase):
    def _write_json(self, path, data, encoding="utf-8"):
        with open(path, "w", encoding=encoding) as f:
            json.dump(data, f)

    def test_bom_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "client.json"
            content = b'\xef\xbb\xbf' + json.dumps({
                "installed": {"client_id": "id", "client_secret": "secret"}
            }).encode()
            p.write_bytes(content)
            cid, csec = ya.load_client(p)
            self.assertEqual(cid, "id")
            self.assertEqual(csec, "secret")

    def test_duplicate_keys_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "client.json"
            content = '{"installed": {"client_id": "good", "client_id": "evil", "client_secret": "secret"}}'
            p.write_text(content)
            with self.assertRaises(SystemExit):
                ya.load_client(p)

    def test_installed_empty_no_fallthrough(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "client.json"
            data = {"installed": {}, "web": {"client_id": "webid", "client_secret": "websecret",
                                             "redirect_uris": ["http://127.0.0.1:8080/"]}}
            self._write_json(p, data)
            with self.assertRaises(SystemExit):
                ya.load_client(p)

    def test_web_evil_redirect_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "client.json"
            data = {"web": {"client_id": "id", "client_secret": "secret",
                            "redirect_uris": ["https://evil.example/cb"]}}
            self._write_json(p, data)
            with self.assertRaises(SystemExit):
                ya.load_client(p)

    def test_web_loopback_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "client.json"
            data = {"web": {"client_id": "id", "client_secret": "secret",
                            "redirect_uris": ["http://127.0.0.1:8080/"]}}
            self._write_json(p, data)
            cid, csec = ya.load_client(p)
            self.assertEqual(cid, "id")

    def test_installed_localhost_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "client.json"
            data = {"installed": {"client_id": "id", "client_secret": "secret",
                                  "redirect_uris": ["http://localhost:8080/"]}}
            self._write_json(p, data)
            cid, csec = ya.load_client(p)
            self.assertEqual(cid, "id")


class TestCallback(unittest.TestCase):
    def _start_wait(self, state="state123", timeout=5):
        redirect_uri, server, thread = ya.wait_for_code(state, timeout=timeout)
        return redirect_uri, server, thread

    def _send_request(self, url, path="/", query=""):
        full = url.rstrip('/') + path + ("?" + query if query else "")
        req = urllib.request.Request(full)
        try:
            with urllib.request.urlopen(req, timeout=2) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_favicon_then_valid_succeeds(self):
        redirect_uri, server, thread = self._start_wait()
        # Send junk favicon request
        status, _ = self._send_request(redirect_uri, "/favicon.ico")
        self.assertEqual(status, 404)
        # Now send valid callback
        state = server.state.expected_state
        code = "authcode123"
        status, _ = self._send_request(redirect_uri, "/", f"state={state}&code={code}")
        self.assertEqual(status, 200)
        thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(server.state.result.get("code"), code)
        server.server_close()

    def test_wrong_state_junk_then_valid(self):
        redirect_uri, server, thread = self._start_wait()
        # wrong state
        status, _ = self._send_request(redirect_uri, "/", "state=wrong&code=x")
        self.assertEqual(status, 400)
        # junk path
        status, _ = self._send_request(redirect_uri, "/junk")
        self.assertEqual(status, 404)
        # valid
        state = server.state.expected_state
        status, _ = self._send_request(redirect_uri, "/", f"state={state}&code=good")
        self.assertEqual(status, 200)
        thread.join(timeout=3)
        self.assertEqual(server.state.result.get("code"), "good")
        server.server_close()

    def test_duplicate_param_rejected_then_valid(self):
        redirect_uri, server, thread = self._start_wait()
        state = server.state.expected_state
        # duplicate code param
        status, _ = self._send_request(redirect_uri, "/", f"state={state}&code=a&code=b")
        self.assertEqual(status, 400)
        # valid
        status, _ = self._send_request(redirect_uri, "/", f"state={state}&code=ok")
        self.assertEqual(status, 200)
        thread.join(timeout=3)
        self.assertEqual(server.state.result.get("code"), "ok")
        server.server_close()

    def test_timeout_returns_empty(self):
        redirect_uri, server, thread = self._start_wait(timeout=1)
        thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertIsNone(server.state.result)
        server.server_close()


class TestExchangeCodeFull(unittest.TestCase):
    def _mock_response(self, data):
        mock_resp = mock.MagicMock()
        mock_resp.read.return_value = json.dumps(data).encode()
        return mock_resp

    def test_global_opener_untouched(self):
        original_opener = urllib.request._opener
        with mock.patch.object(ya.urllib.request, 'build_opener') as mock_build:
            mock_opener = mock.MagicMock()
            mock_build.return_value = mock_opener
            mock_resp = self._mock_response({
                "refresh_token": "rt", "access_token": "at",
                "token_type": "Bearer", "expires_in": 3600, "scope": "s"
            })
            mock_opener.open.return_value.__enter__.return_value = mock_resp
            ya.exchange_code_full("cid", "csec", "code", "http://127.0.0.1:8080/")
        self.assertIs(urllib.request._opener, original_opener)

    def test_token_type_required(self):
        with mock.patch.object(ya.urllib.request, 'build_opener') as mock_build:
            mock_opener = mock.MagicMock()
            mock_build.return_value = mock_opener
            mock_resp = self._mock_response({
                "refresh_token": "rt", "access_token": "at", "scope": "s"
            })
            mock_opener.open.return_value.__enter__.return_value = mock_resp
            with self.assertRaises(SystemExit):
                ya.exchange_code_full("cid", "csec", "code", "http://127.0.0.1:8080/")

    def test_expires_in_positive_int(self):
        with mock.patch.object(ya.urllib.request, 'build_opener') as mock_build:
            mock_opener = mock.MagicMock()
            mock_build.return_value = mock_opener
            for bad in [0, -1, True, "3600"]:
                mock_resp = self._mock_response({
                    "refresh_token": "rt", "access_token": "at",
                    "token_type": "Bearer", "expires_in": bad, "scope": "s"
                })
                mock_opener.open.return_value.__enter__.return_value = mock_resp
                with self.assertRaises(SystemExit):
                    ya.exchange_code_full("cid", "csec", "code", "http://127.0.0.1:8080/")

    def test_no_secret_in_error(self):
        with mock.patch.object(ya.urllib.request, 'build_opener') as mock_build:
            mock_opener = mock.MagicMock()
            mock_build.return_value = mock_opener
            mock_opener.open.side_effect = urllib.error.HTTPError(
                "url", 400, "Bad Request", None, None)
            with self.assertRaises(SystemExit) as cm:
                ya.exchange_code_full("cid", "csec", "code", "http://127.0.0.1:8080/")
            self.assertNotIn("csec", str(cm.exception))


class TestStoreToken(unittest.TestCase):
    def test_hardlink_refused(self):
        with tempfile.TemporaryDirectory() as d:
            old_cwd = os.getcwd()
            os.chdir(d)
            try:
                # Create file with hardlink
                p = Path("yt_refresh_snap.txt")
                p.write_text("dummy")
                os.link(p, "hardlink")
                with self.assertRaises(SystemExit):
                    ya.store_token("snap", "valid_token")
            finally:
                os.chdir(old_cwd)

    def test_full_write_and_fsync(self):
        with tempfile.TemporaryDirectory() as d:
            old_cwd = os.getcwd()
            os.chdir(d)
            try:
                with mock.patch.object(ya.shutil, 'which', return_value=None):
                    token = "A" * 1000
                    ya.store_token("snap", token)
                    out = Path("yt_refresh_snap.txt")
                    self.assertTrue(out.exists())
                    self.assertEqual(out.read_text(), token)
                    # Check mode 0600
                    mode = os.stat(out).st_mode & 0o777
                    self.assertEqual(mode, 0o600)
            finally:
                os.chdir(old_cwd)


class TestMain(unittest.TestCase):
    def test_expect_channel_id_invalid_exits_before_browser(self):
        with mock.patch.object(ya, 'find_client_json') as mock_find, \
             mock.patch.object(ya, 'load_client') as mock_load, \
             mock.patch.object(ya.webbrowser, 'open') as mock_open:
            mock_find.return_value = Path("dummy.json")
            mock_load.return_value = ("id", "secret")
            with self.assertRaises(SystemExit):
                ya.main(["snap", "--expect-channel-id", "bad"])
            mock_open.assert_not_called()

    def test_dry_run_uses_valid_port(self):
        with mock.patch.object(ya, 'find_client_json') as mock_find, \
             mock.patch.object(ya, 'load_client') as mock_load:
            mock_find.return_value = Path("dummy.json")
            mock_load.return_value = ("id", "secret")
            with mock.patch.object(ya, 'build_auth_url') as mock_build:
                ya.main(["snap", "--dry-run"])
                mock_build.assert_called_once_with("id", "http://127.0.0.1:8080/", "dry")


if __name__ == "__main__":
    unittest.main()
```

## 4. Behaviour Changes Owner Must Know

1. **PKCE is now mandatory** – The OAuth flow uses S256 PKCE. The verifier is generated automatically and sent with the token exchange. No user action needed.
2. **Stricter input validation** – All sensitive strings (refresh token, client_id, client_secret, code, state, access token) must be printable ASCII without whitespace or control characters. If any such value is invalid, the program exits with a Hinglish error message.
3. **Redirect URI port validation** – Port `0` and leading-zero ports (e.g. `00080`) are rejected. Port must be 1–65535. The dry-run now uses port `8080` as a placeholder instead of `0`.
4. **Client JSON parsing** – UTF-8 BOM is accepted; duplicate JSON keys are rejected; if `installed` key is present it must be a valid dict (no fallthrough to `web`); web clients must have at least one loopback redirect URI.
5. **Callback handling is now robust** – The server processes up to 50 requests and waits for a valid callback (exactly `/` path, exactly one state matching via `compare_digest`, and code xor error). Junk requests (favicon, wrong path, wrong state, duplicate params) get 404/400 and do not consume the wait. Timeout is enforced as a deadline.
6. **`exchange_code_full` no longer touches the global opener** – It uses a local opener. Also, `token_type` must be `Bearer` (case-insensitive) and `expires_in` if present must be a positive integer.
7. **`store_token` local file safety** – Existing files with multiple hardlinks are refused. Writes are looped until all bytes are written, followed by `fsync`. File mode is 0600 with `O_NOFOLLOW`.
8. **`--expect-channel-id` validation moved early** – Invalid format now exits before opening the browser.
9. **Identity record is written after token storage** – If the record write fails after a successful store, a warning is printed (token is already stored). Previously, the record could claim an issued token even if storage failed.
10. **All existing behaviour preserved** – Constants, `find_client_json`, identity/scope verification, owner confirmation flow, dry-run printing, Hinglish messages, and `SystemExit` error style remain unchanged.

## 5. NOT VERIFIED List

- **Actual Google OAuth server interaction** – Not tested (no real network). The flow is verified via mocks and local loopback HTTP only.
- **`gh` CLI real secret set** – Not tested; `subprocess.run` is mocked. The fallback to local file is tested.
- **Windows-specific behaviour** – `os.fchmod` and `os.O_NOFOLLOW` are guarded, but actual Windows execution has not been tested.
- **Extreme concurrency** – The callback server handles sequential requests; parallel request handling is not tested.
- **Very large token/scope values** – Length limits are enforced, but boundary values near 4096/8192 are not exhaustively tested.
- **Identity module (`yt_channel_identity`)** – Not tested; its API is assumed as given.
- **Real browser opening** – `webbrowser.open` is mocked; actual browser launch not tested.
- **File system edge cases** – Hardlink refusal tested, but symlink scenarios on Windows are not verified.
- **Performance under load** – The 50-request cap is a safety limit; behaviour under rapid junk requests is not stress-tested.