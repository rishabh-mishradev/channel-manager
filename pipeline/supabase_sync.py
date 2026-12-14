"""Supabase app_state sync — nightly pack seedha cloud state mein (Bug 2).

Pehle: GitHub Actions nightly-pack.json artifact banata tha aur Rishabh
ko haath se app Settings mein import karna padta tha. Ab nightly khud
app_state row padh kar pack ko state ke andar merge karke wapas likhta
hai — app khulte hi sync se naya data mil jata hai, manual upload khatm.

Row kaunsi (frontend-backend milan, 14 Dec 2026): app ab cloud row
user-id (Supabase auth uuid) par rakhta hai, purani id='rishabh' row
sirf migration ke liye padhi jati hai. Backend bhi wahi karega:
  1. SUPABASE_STATE_ROW_ID env (purana naam SUPABASE_STATE_ID bhi)
     set ho toh pakki wahi row — sabse surakshit raasta.
  2. Warna service role se app_state ki rows list karke user-id
     (uuid shape) wali woh row jismein asal data hai, unmein sabse
     nayi updated_at wali. Data wali user row milte hi legacy row
     kabhi nahi chhui jati, chahe legacy nayi dikhe — migration ke
     baad legacy purani copy hai.
  3. User row khaali ho aur legacy mein data ho toh legacy hi chalegi
     (app migration sync mein use user row par le jayega; khaali user
     row par nightly likh dene se app legacy padhna band kar deta aur
     asal data chhup jata).
  4. Koi row hi na ho toh legacy id='rishabh' se shuruaat (purana
     vyavhaar), app pehle sync mein user row bana lega.
Likha hamesha usi row par jata hai jo padhi gayi — upsert bina fetch
ke aaye toh pehle row dhoondhi jati hai, andhe mein legacy par nahi
likha jata. Ajnabi (uuid na ho, legacy bhi na ho) row kabhi nahi
chuni jati.

Merge bilkul app ke nightlyPackFile import jaisa hai (app.js padh kar):
  pack.prompts     -> db.nightlyPrompts
  pack.replyDrafts -> db.nightlyReplyDrafts
  pack.usage       -> db.usage mein jod (calls add, last max)
  har prompt       -> db.posts mein IDEA post (title pehle se ho toh nahi)
  pack.trends      -> db.trends (app shape mein, topic dedupe)
  db.updatedAt     -> abhi ka samay (app cloud ko naya samjhe)

Format guard (Mercury jaanch ka bacha kinara, 14 Dec 2026): JS import
par formatViolation tha, par ye seedha-Supabase raasta use bypass kar
deta tha. Ab merge mein bhi wahi jaanch hai — banned format
(painting/anime/cartoon/cgi/illustration/digital-art sab channel par;
ai-visual RamTech/FrameWala par; stock SnapBakchod par, stock-photo
sab par — channel_formats.FORMAT_RULES + real_photo_rules se) wala
nightly prompt na post banta hai, na nightlyPrompts mein state mein
jata hai. Ginti + wajah summary ke format_blocked_count /
format_blocked mein aati hai. "painting BAN hai / cartoon nahi
chalega / BAN: ..." jaisi manahi wali baat violation NAHI hai, aur
RamTech par motion-graphics / real B-roll (stock B-roll bhi) / live
demo / mockup allowed hai.

Secrets: SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY env se (GitHub
Secrets). Purana naam SUPABASE_SERVICE_KEY (media_host.py wala) bhi
chalega. Service role RLS bypass karta hai isliye sirf GitHub Actions
mein rahega — code/chat/log mein kabhi nahi, yahan print bhi nahi hota.
Anon key se likhna NAHI hoga: RLS owner-only hai, anon write fail hoga
aur jhootha 'sync ho gaya' daava banega. Secret na ho toh saaf skip —
artifact fallback nightly.yml mein bana rehta hai.

Generation jobs: canonical jagah state['generation_jobs'] hai — app
ka db.generation_jobs bilkul wahi naam hai, sync mein wahi jata hai.
Purana naam generationQueue mile toh generation_jobs mein mil jata
hai (dedupe id se) aur alag queue nahi rehti. Post par
generation_status='queued' ho aur usi post ka job generation_jobs
mein bhi queued ho toh job ek hi baar chalta hai (job canonical),
nateeja job + jude post dono par likha jata hai:
generation_status/status, media_url, generation_error,
generation_artifact, generated_at. Saath mein post ke analysisNote
mein ek line bhi, taaki haal har jagah dikhe.
"""
import copy
import datetime
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

try:
    from channel_formats import FORMAT_RULES as _CHANNEL_FORMAT_RULES
except ImportError:  # alag cwd/package se import ho toh pipeline dir jodo
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from channel_formats import FORMAT_RULES as _CHANNEL_FORMAT_RULES

CHANNEL_NAMES = {"snap": "SnapBakchod", "ramtech": "RamTech Labs",
                 "editing": "FrameWala"}
LEGACY_STATE_ID = "rishabh"   # purani row; app migration ke liye padhta hai
STATE_ID = LEGACY_STATE_ID    # purana naam, bahar ke code ke liye
JOB_CONTAINERS = ("generation_jobs", "posts")  # canonical pehle
NOTE_PREFIX = "Generation (nightly):"
_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def _now_iso(now=None):
    if now:
        return now
    return datetime.datetime.now(datetime.timezone.utc).isoformat(
        timespec="seconds").replace("+00:00", "Z")


def config(env=None):
    """(url, service_key, explicit_row_id) — key kabhi bahar print nahi.
    explicit_row_id khaali matlab row khud dhoondho (SupabaseState)."""
    env = env if env is not None else os.environ
    url = (env.get("SUPABASE_URL") or "").strip().rstrip("/")
    key = ((env.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
           or (env.get("SUPABASE_SERVICE_KEY") or "").strip())
    state_id = ((env.get("SUPABASE_STATE_ROW_ID") or "").strip()
                or (env.get("SUPABASE_STATE_ID") or "").strip())
    return url, key, state_id


def _row_has_data(row):
    data = row.get("data") if isinstance(row, dict) else None
    return isinstance(data, dict) and bool(data)


def pick_state_row(rows):
    """app_state rows mein se sahi row chuno -> (row_id, source, data).
    Niyam upar docstring mein; galat/ajnabi row kabhi nahi chunti."""
    rows = [r for r in (rows or [])
            if isinstance(r, dict) and str(r.get("id") or "").strip()]
    by_newest = sorted(rows, key=lambda r: str(r.get("updated_at") or ""),
                       reverse=True)
    user_rows = [r for r in by_newest
                 if _UUID_RE.match(str(r["id"]).strip())]
    for row in user_rows:                    # data wali user row pehle
        if _row_has_data(row):
            return str(row["id"]).strip(), "user-id", row["data"]
    legacy = next((r for r in by_newest
                   if str(r["id"]).strip() == LEGACY_STATE_ID), None)
    if legacy is not None and _row_has_data(legacy):
        return LEGACY_STATE_ID, "legacy", legacy["data"]
    if user_rows:                            # khaali user row hi hai
        return str(user_rows[0]["id"]).strip(), "user-id", {}
    if legacy is not None:
        return LEGACY_STATE_ID, "legacy", {}
    return LEGACY_STATE_ID, "legacy-fallback-new", {}


def redact(text, env=None):
    """Kisi bhi error/log text se secret value hata do (belt + braces)."""
    _, key, _ = config(env)
    out = str(text)
    if key:
        out = out.replace(key, "<redacted>")
    return out


def _default_opener(method, url, headers, body):
    req = urllib.request.Request(url, data=body, headers=headers,
                                 method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


class SupabaseState:
    """app_state REST client. opener test ke liye inject hota hai:
    opener(method, url, headers, body_bytes) -> (status, text)."""

    def __init__(self, env=None, opener=None):
        self.env = env if env is not None else os.environ
        self.url, self._key, explicit = config(self.env)
        # state_id fetch/upsert par pakka hota hai; env wali row pehle se
        # pakki hai. row_source summary ke liye (env/user-id/legacy...).
        self.state_id = explicit or None
        self.row_source = "env" if explicit else None
        self._fetched_data = None
        self.opener = opener or _default_opener

    @property
    def ready(self):
        return bool(self.url and self._key)

    def missing(self):
        miss = []
        if not self.url:
            miss.append("SUPABASE_URL")
        if not self._key:
            miss.append("SUPABASE_SERVICE_ROLE_KEY")
        return miss

    def _headers(self, extra=None):
        h = {"apikey": self._key,
             "Authorization": f"Bearer {self._key}",
             "Content-Type": "application/json"}
        h.update(extra or {})
        return h

    def _get_rows(self, params):
        q = urllib.parse.urlencode(params)
        status, text = self.opener(
            "GET", f"{self.url}/rest/v1/app_state?{q}",
            self._headers(), None)
        if status != 200:
            raise RuntimeError(redact(
                f"app_state padhna fail HTTP {status}: {text[:200]}",
                self.env))
        rows = json.loads(text or "[]")
        return rows if isinstance(rows, list) else []

    def _resolve_row(self):
        """Sahi row pakki karo (ek hi baar network). Env row ho toh wahi
        padho; warna service role se saari rows list karke pick_state_row.
        Padhha data cache mein rehta hai taaki fetch dobara na mare."""
        if self._fetched_data is not None:
            return
        if self.row_source == "env":
            rows = self._get_rows(
                {"id": f"eq.{self.state_id}",
                 "select": "id,data,updated_at"})
            data = rows[0].get("data") if rows else None
            self._fetched_data = data if isinstance(data, dict) else {}
            return
        rows = self._get_rows(
            {"select": "id,data,updated_at",
             "order": "updated_at.desc"})
        self.state_id, self.row_source, data = pick_state_row(rows)
        self._fetched_data = data if isinstance(data, dict) else {}

    def fetch(self):
        """State dict laao. Row na ho toh {} (pehli baar)."""
        self._resolve_row()
        return copy.deepcopy(self._fetched_data)

    def upsert(self, state):
        # Bina fetch ke bhi galat row par nahi: pehle row pakki karo.
        self._resolve_row()
        body = json.dumps(
            {"id": self.state_id, "data": state,
             "updated_at": _now_iso()}).encode()
        status, text = self.opener(
            "POST", f"{self.url}/rest/v1/app_state",
            self._headers({"Prefer": "resolution=merge-duplicates,"
                                     "return=minimal"}), body)
        if status not in (200, 201, 204):
            raise RuntimeError(redact(
                f"app_state likhna fail HTTP {status}: {text[:200]}",
                self.env))
        return {"ok": True, "status": status}

    def upsert_generation_job(self, job):
        """generation_jobs ledger mein ek row (schema.sql wali table).
        Table abhi na bani ho toh error wapas — poora sync nahi rukta."""
        body = json.dumps({
            "id": str(job.get("id") or ""),
            "channel": job.get("channel") or "snap",
            "kind": job.get("kind") or "reel",
            "generation_status": job.get("generation_status") or "blocked",
            "media_url": job.get("media_url") or "",
            "generation_error": (job.get("error")
                                 or job.get("generation_error") or ""),
            "payload": {k: job.get(k) for k in
                        ("container", "artifact", "media_note")},
            "updated_at": _now_iso()}).encode()
        status, text = self.opener(
            "POST", f"{self.url}/rest/v1/generation_jobs",
            self._headers({"Prefer": "resolution=merge-duplicates,"
                                     "return=minimal"}), body)
        if status not in (200, 201, 204):
            return {"ok": False, "error": redact(
                f"generation_jobs ledger fail HTTP {status} "
                f"(schema.sql chalaya?): {text[:160]}", self.env)}
        return {"ok": True, "status": status}

    def renew_signed_url(self, bucket, object_path, expires_in=604800):
        """Bucket/path se naya signed URL (renewal) — upload nahi."""
        from media_host import supabase_signed_url
        env2 = dict(self.env)
        if not (env2.get("SUPABASE_SERVICE_KEY") or "").strip():
            env2["SUPABASE_SERVICE_KEY"] = self._key
        env2["SUPABASE_URL"] = self.url
        env2["SUPABASE_MEDIA_BUCKET"] = bucket or "media-temp"
        return supabase_signed_url(object_path, expires_in=expires_in,
                                   env=env2)

    def upload_media(self, local_path, object_path, bucket=None):
        """Generated file Supabase Storage (private bucket) mein daalo,
        signed URL wapas. Bucket na ho / fail ho toh {'error': wajah} —
        jhootha media_url kabhi nahi banta."""
        bucket = bucket or (self.env.get("SUPABASE_MEDIA_BUCKET")
                            or "media-temp")
        with open(local_path, "rb") as f:
            data = f.read()
        ext = os.path.splitext(local_path)[1].lower()
        ctype = {".mp4": "video/mp4", ".mov": "video/quicktime",
                 ".mp3": "audio/mpeg", ".wav": "audio/wav",
                 ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                 ".png": "image/png"}.get(ext, "application/octet-stream")
        url = (f"{self.url}/storage/v1/object/{bucket}/"
               f"{urllib.parse.quote(object_path)}")
        status, text = self.opener(
            "POST", url,
            self._headers({"Content-Type": ctype, "x-upsert": "true"}),
            data)
        if status not in (200, 201) and (
                "bucket" in text.lower() or status == 404):
            # Bucket schema.sql se banta tha; woh na chala ho toh
            # service_role khud private bucket bana kar ek baar retry
            # kare — warna har media_url yahin ruk jata tha (14 Dec).
            bstatus, _btext = self.opener(
                "POST", f"{self.url}/storage/v1/bucket",
                self._headers({"Content-Type": "application/json"}),
                json.dumps({"id": bucket, "name": bucket,
                            "public": False}).encode())
            if bstatus in (200, 201, 409):
                status, text = self.opener(
                    "POST", url,
                    self._headers({"Content-Type": ctype,
                                   "x-upsert": "true"}), data)
        if status not in (200, 201):
            return {"error": redact(
                f"storage upload fail HTTP {status} (bucket '{bucket}' "
                f"hai? schema.sql chalao): {text[:160]}", self.env)}
        # Signed URL media_host ke maujood raaste se (7 din — app preview)
        try:
            from media_host import supabase_signed_url
            env2 = dict(self.env)
            # Khaali override jad (ChatGPT P0): workflow mein secret na
            # ho toh SUPABASE_SERVICE_KEY="" env mein aa jata hai aur
            # setdefault use badalta nahi — signed URL bina wajah fail.
            if not (env2.get("SUPABASE_SERVICE_KEY") or "").strip():
                env2["SUPABASE_SERVICE_KEY"] = self._key
            env2["SUPABASE_URL"] = self.url
            signed = supabase_signed_url(object_path, expires_in=604800,
                                         env=env2)
            if signed.get("url"):
                return {"url": signed["url"], "bucket": bucket,
                        "object_path": object_path,
                        "note": "signed URL 7 din chalega"}
            return {"error": f"signed URL nahi bana: {signed.get('error')}",
                    "bucket": bucket, "object_path": object_path}
        except Exception as e:  # noqa: BLE001 — wajah report mein jayegi
            return {"error": redact(f"signed URL fail: {e}", self.env),
                    "bucket": bucket, "object_path": object_path}


# ---------------- pack merge (app import ka mirror) ----------------

def _nightly_post_id(channel, title):
    h = hashlib.sha1(f"{channel}|{title}".encode()).hexdigest()[:12]
    return f"nightly-{h}"            # cleanId regex ke andar hai


# ---------------- format guard (JS formatViolation ka backend mirror) ----------------
# Banned suchi ka ek hi sach channel_formats.FORMAT_RULES hai (woh khud
# real_photo_rules padhta hai). Upar se sirf wohi joda hai jo app.js ke
# FORMAT_RULES / real_photo_rules mein saaf hai par channel_formats ke
# naam-roop mein nahi aata:
#   snap    : bare "stock" bhi BAN (app niyam; per-line asal photo hi)
#   editing : "fake ai" / "ai demo" (app niyam; channel_formats mein
#             sirf poora "fake ai demo" hai)
#   sab     : watercolor/brushwork/illustrated (real_photo_rules ki
#             painting-shaili, channel_formats mein naam se nahi)
# RamTech par bare "stock" BAN nahi hai — Pexels/Pixabay real B-roll
# (stock B-roll) allowed hai; "stock photo" phir bhi sab par BAN hai.
_FORMAT_EXTRA_BANNED = {
    "snap": ("stock",),
    "ramtech": (),
    "editing": ("fake ai", "ai demo"),
}
_REAL_PHOTO_EXTRA = ("watercolor", "watercolour", "brushwork",
                     "brush strokes", "illustrated")
_FORMAT_HINT = {
    "snap": "har line ki ekdum real-life photo chalegi",
    "ramtech": ("asal demo/screen-record, motion-graphics, real "
                "B-roll aur mockup chalega"),
    "editing": "asal before/after split-screen chalega",
}
# Prompt ke woh field jo asal content hai. visual_rule/forbidden/
# analytics_note niyam-hisaab hai, content nahi — woh jaanche nahi
# jate, warna nightly prompt apne hi BAN-niyam par atak jayega.
_FORMAT_FIELDS = ("topic", "title", "script", "prompt", "description",
                  "caption", "source", "format", "visual_format",
                  "visualFormat", "style", "visual_style",
                  "visualStyle", "visual")
_NEG_BEFORE = {"not", "no", "never", "without", "bina", "nahi",
               "nahin", "mat"}
_NEG_AFTER = {"ban", "banned", "band", "nahi", "nahin", "mat",
              "forbidden", "manahi", "mana", "not"}


def _norm_format_text(text):
    """ai_visual / ai-visual / aiVisual — teeno ek roop mein."""
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(text or ""))
    s = s.lower().replace("_", " ").replace("-", " ")
    return re.sub(r"\s+", " ", s)


def _banned_terms(channel):
    rule = _CHANNEL_FORMAT_RULES.get(channel) or {}
    terms = {_norm_format_text(b) for b in rule.get("banned") or []}
    terms.update(_FORMAT_EXTRA_BANNED.get(channel, ()))
    terms.update(_REAL_PHOTO_EXTRA)
    # Lamba/specific pehle: wajah mein "stock photo" aaye, sirf
    # "stock" nahi; "fake ai demo" aaye, "ai demo" nahi.
    return sorted(terms, key=lambda t: (-len(t), t))


def _strip_manahi(text):
    """Manahi wali baat hata do — woh positive maang nahi hai.

    "BAN: painting style, anime/cartoon/illustration/CGI, ..." wali
    poori suchi, "painting/anime/cartoon BAN" wala slash-roop aur
    "painting, anime, cartoon ban hai" wala comma-roop yahi saaf
    hota hai (nightly prompt mein ye teeno asal mein aate hain)."""
    s = _norm_format_text(text)
    s = re.sub(r"\b(?:ban|banned|forbidden|manahi|mana hai)\s*:"
               r"[^.;\n]*", " ", s)
    s = re.sub(r"\b[\w]+(?:\s*/\s*[\w]+)+\s+"
               r"(?:ban|banned|band|nahi|nahin)\b", " ", s)
    s = re.sub(r"\b[\w]+(?:\s*,\s*[\w]+)+\s+"
               r"(?:ban|banned|band)\b", " ", s)
    return s


def _term_positive_in_clause(tokens, term_words):
    """Clause mein term positive roop mein hai kya?

    Aas-paas manahi shabd ho ("painting BAN hai", "cartoon nahi
    chalega", "bina cartoon", "not a painting") toh woh occurrence
    violation nahi; ek bhi positive occurrence mile toh violation."""
    n = len(term_words)
    for i in range(len(tokens) - n + 1):
        if tokens[i:i + n] != term_words:
            continue
        before = tokens[max(0, i - 2):i]
        after = tokens[i + n:i + n + 3]
        if any(w in _NEG_BEFORE for w in before):
            continue
        if any(w in _NEG_AFTER for w in after):
            continue
        return True
    return False


def format_violation(channel, prompt):
    """Nightly prompt banned format maangta ho toh wajah, warna "".

    JS formatViolation ka mirror, par manahi-jaanch clause-wise hai
    taaki "painting BAN hai, cartoon style reel" mein painting ki
    manahi cartoon ko na bachaye."""
    if channel not in CHANNEL_NAMES or not isinstance(prompt, dict):
        return ""
    hay = "\n".join(str(prompt.get(f) or "") for f in _FORMAT_FIELDS)
    cleaned = _strip_manahi(hay)
    clauses = re.split(r"[.;\n,|]|\b(?:lekin|magar|but)\b", cleaned)
    clause_tokens = [re.findall(r"[a-z0-9]+", c) for c in clauses]
    for term in _banned_terms(channel):
        words = term.split()
        if any(_term_positive_in_clause(toks, words)
               for toks in clause_tokens):
            return (f"{CHANNEL_NAMES[channel]} par '{term}' BAN hai — "
                    f"{_FORMAT_HINT[channel]}")
    return ""



def extract_histories(state):
    """State se prompt-hash + hook history nikalo (dedupe/rotation ka
    asal bhandar). Jagah kram se: top-level nightlyPromptHistory /
    nightlyHookHistory, warna nightlyPrompts ke andar rakhi copy
    (app ka migrate() top-level naye field uda deta hai, par
    nightlyPrompts ke object jaise-ke-taise rakhta hai — isliye merge
    history prompt ke andar bhi rakhta hai), warna prompts ke apne
    hash/hook_id. Kuch na ho toh khaali — nakli history nahi."""
    st = state if isinstance(state, dict) else {}
    hashes = [h for h in st.get("nightlyPromptHistory") or []
              if isinstance(h, str) and h]
    hooks = {}
    raw_hooks = st.get("nightlyHookHistory")
    if isinstance(raw_hooks, dict):
        hooks = {ch: [h for h in v or [] if isinstance(h, str) and h]
                 for ch, v in raw_hooks.items() if isinstance(v, list)}
    prompts = [p for p in st.get("nightlyPrompts") or []
               if isinstance(p, dict)]
    if not hashes:
        for p in prompts:
            carried = [h for h in p.get("prompt_history") or []
                       if isinstance(h, str) and h]
            if len(carried) > len(hashes):
                hashes = carried
    if not any(hooks.values()):
        for p in prompts:
            carried = p.get("hook_history")
            if isinstance(carried, dict) and any(
                    isinstance(v, list) and v for v in carried.values()):
                hooks = {ch: [h for h in v or []
                              if isinstance(h, str) and h]
                         for ch, v in carried.items()
                         if isinstance(v, list)}
                break
    for p in prompts:      # aakhri raat ke prompt bhi history mein pakke
        if p.get("hash") and p["hash"] not in hashes:
            hashes.append(p["hash"])
        ch, hid = p.get("channel"), p.get("hook_id")
        if ch in CHANNEL_NAMES and hid:
            lst = hooks.setdefault(ch, [])
            if not lst or lst[-1] != hid:
                lst.append(hid)
    return list(dict.fromkeys(hashes))[-500:], {
        ch: h[-60:] for ch, h in hooks.items()}


def merge_pack_into_state(state, pack, now=None):
    """(naya_state, summary). Purana state badla nahi jata (deepcopy).
    App ke maujood data (posts/replies/shayari/paused...) ko haath nahi
    lagta — sirf nightly wale hisse aur naye IDEA post judte hain."""
    st = copy.deepcopy(state) if isinstance(state, dict) else {}
    pack = pack if isinstance(pack, dict) else {}
    prompts_all = [p for p in pack.get("prompts") or []
                   if isinstance(p, dict)]
    # Format guard: banned format wala prompt na post banega, na
    # nightlyPrompts mein state mein jayega — ginti+wajah summary mein.
    prompts, format_blocked = [], []
    for pr in prompts_all:
        ch = pr.get("channel")
        wajah = format_violation(ch, pr) if ch in CHANNEL_NAMES else ""
        if wajah:
            format_blocked.append({
                "channel": ch,
                "title": str(pr.get("topic") or pr.get("title")
                             or "Nightly idea"),
                "reason": wajah})
            continue
        prompts.append(pr)
    drafts = [d for d in pack.get("replyDrafts") or []
              if isinstance(d, dict)]
    # Dedupe/hook history state mein pakki (14 Dec): pack apni updated
    # history laata hai; na laaye toh purani history + aaj ke prompt
    # hash/hook jod kar banti hai. Top-level ke saath har prompt ke
    # andar bhi copy — app migrate top-level naya field uda de toh
    # bhi history nightlyPrompts se wapas mil jayegi (extract_histories).
    old_hashes, old_hooks = extract_histories(st)
    hashes = [h for h in pack.get("promptHistory") or []
              if isinstance(h, str) and h] or list(old_hashes)
    for pr in prompts:
        if pr.get("hash") and not pr.get("repeat_90d") \
                and pr["hash"] not in hashes:
            hashes.append(pr["hash"])
    hashes = list(dict.fromkeys(hashes))[-500:]
    pack_hooks = pack.get("hookHistory")
    hooks = ({ch: [h for h in v or [] if isinstance(h, str) and h]
              for ch, v in pack_hooks.items() if isinstance(v, list)}
             if isinstance(pack_hooks, dict) and pack_hooks
             else {ch: list(v) for ch, v in old_hooks.items()})
    for pr in prompts:
        ch, hid = pr.get("channel"), pr.get("hook_id")
        if ch in CHANNEL_NAMES and hid and not pr.get("repeat_90d"):
            lst = hooks.setdefault(ch, [])
            if not lst or lst[-1] != hid:
                lst.append(hid)
    hooks = {ch: h[-60:] for ch, h in hooks.items()}
    for pr in prompts:
        pr["prompt_history"] = hashes[-270:]
        pr["hook_history"] = hooks
    st["nightlyPromptHistory"] = hashes
    st["nightlyHookHistory"] = hooks
    st["nightlyPrompts"] = prompts
    st["nightlyReplyDrafts"] = drafts

    usage = st.get("usage") if isinstance(st.get("usage"), dict) else {}
    for name, u in (pack.get("usage") or {}).items():
        if not isinstance(u, dict):
            continue
        cur = usage.get(name) if isinstance(usage.get(name), dict) else {}
        cur = {"calls": int(cur.get("calls") or 0)
               + int(u.get("calls") or 0),
               "last": max(str(cur.get("last") or ""),
                           str(u.get("last") or ""))}
        usage[name] = cur
    st["usage"] = usage

    posts = st.get("posts") if isinstance(st.get("posts"), list) else []
    titles = {str(p.get("title") or "") for p in posts
              if isinstance(p, dict)}
    post_ids = {str(p.get("id") or "") for p in posts
                if isinstance(p, dict)}
    today = _now_iso(now)[:10]
    added = 0
    for pr in prompts:
        ch = pr.get("channel")
        if ch not in CHANNEL_NAMES:
            continue
        # Title hook line se (har raat naya), dedupe prompt hash se.
        # Pehle title topic|channel pakka tha — pehli raat ke baad
        # IDEA post kabhi judta hi nahi tha, chahe prompt naya ho.
        # Hook/hash na ho (purana pack) toh purana title-dedupe hi.
        headline = (pr.get("hook_line") or pr.get("title")
                    or pr.get("topic") or "Nightly idea")
        title = f"{headline} | {CHANNEL_NAMES[ch]}"
        post_id = _nightly_post_id(
            ch, pr["hash"] if pr.get("hash") else title)
        if post_id in post_ids:
            continue
        if not pr.get("hash") and title in titles:
            continue
        if title in titles:      # wahi hook line phir aayi (naya cycle)
            title = f"{headline} ({today}) | {CHANNEL_NAMES[ch]}"
        titles.add(title)
        post_ids.add(post_id)
        note = pr.get("analytics_note") or ""
        if pr.get("hook_id"):
            note = (f"Hook: {pr['hook_id']}"
                    + (f" — {note}" if note else ""))
        posts.append({
            "id": post_id, "channel": ch,
            "platform": "", "title": title,
            "script": pr.get("script") or pr.get("prompt") or "",
            "description": pr.get("description") or "",
            "caption": pr.get("caption") or "",
            "source": f"Nightly cron ({pr.get('source') or 'local'})",
            "musicSource": "Pixabay / library", "rights": "green",
            "status": "IDEA", "scheduleDate": "", "scheduleTime": "",
            "views": 0, "likes": 0, "comments": 0, "shares": 0,
            "saves": 0, "retention": 0, "flops": 0,
            "analysisNote": note,
            "media_url": pr.get("media_url") or "",
            "thumbnail_url": pr.get("thumbnail_url") or "",
            "created": today, "format": "short"})
        added += 1
    st["posts"] = posts

    trends = st.get("trends") if isinstance(st.get("trends"), list) else []
    seen_topics = {str(t.get("topic") or "").strip().lower()
                   for t in trends if isinstance(t, dict)}
    trends_added = 0
    for t in pack.get("trends") or []:
        if not isinstance(t, dict) or t.get("error"):
            continue
        topic = str(t.get("topic") or "").strip()
        if not topic or topic.lower() in seen_topics:
            continue
        seen_topics.add(topic.lower())
        ch = t.get("channel") if t.get("channel") in CHANNEL_NAMES else "snap"
        trends.append({
            "id": _nightly_post_id(ch, "trend|" + topic), "channel": ch,
            "topic": topic, "source": str(t.get("source") or "nightly"),
            "score": 5, "created": today})
        trends_added += 1
    st["trends"] = trends[-30:]

    # Analytics/posting haalat bhi state mein — app ka migrate ab ye
    # field preserve karta hai aur Analysis tab mein dikhata hai
    # (14 Dec milan), isliye nightly ka hisaab app tak pahunchta hai.
    if pack.get("analytics") is not None:
        st["nightlyAnalytics"] = pack["analytics"]
        try:
            from analytics_api import apply_metrics_to_posts
            apply_metrics_to_posts(
                st, (pack["analytics"] or {}).get("metrics_by_post_id"))
        except Exception:
            pass
    # nightlyReplyDrafts asal Reply queue mein (dedupe id/dedup_key/ledger)
    replies = st.get("replies") if isinstance(st.get("replies"), list) else []
    seen_r = {str(r.get("dedup_key") or r.get("id") or "")
              for r in replies if isinstance(r, dict)}
    sent_keys = {str(x.get("dedup_key") or "")
                 for x in st.get("replyLedger") or []
                 if isinstance(x, dict) and x.get("status") in ("sent", "attempting")}
    for d in drafts:
        key = str(d.get("dedup_key") or d.get("id") or "")
        if not key or key in seen_r or key in sent_keys:
            continue
        seen_r.add(key)
        replies.append({"id": d.get("id"), "comment_id": d.get("comment_id") or d.get("id"),
                        "channel": d.get("channel"), "platform": d.get("platform", "instagram"),
                        "author": d.get("author", ""), "text": d.get("text", ""),
                        "draft": d.get("draft") or "", "kind": d.get("kind", ""),
                        "action": d.get("action", ""), "needs_approval": True,
                        "dedup_key": d.get("dedup_key", ""), "status": "PENDING",
                        "created": today})
    st["replies"] = replies
    if pack.get("winnerFlop") is not None:
        st["nightlyWinnerFlop"] = pack["winnerFlop"]
    if pack.get("posting") is not None:
        st["nightlyPosting"] = pack["posting"]
    normalize_generation_jobs(st)
    st["nightlyPackBuilt"] = pack.get("built") or _now_iso(now)
    st["updatedAt"] = _now_iso(now)
    summary = {"prompts": len(prompts),
               "prompt_history": len(hashes),
               "hook_history": {ch: len(h) for ch, h in hooks.items()},
               "prompts_received": len(prompts_all),
               "reply_drafts": len(drafts),
               "posts_added": added, "trends_added": trends_added,
               "format_blocked_count": len(format_blocked),
               "format_blocked": format_blocked,
               "usage_names": sorted(usage)}
    return st, summary


# ---------------- generation jobs: uthana + nateeja likhna ----------------

def normalize_generation_jobs(state):
    """Canonical naam generation_jobs (app ka db.generation_jobs wahi).
    Purana generationQueue usi mein mil jata hai, id dedupe ke saath,
    aur alag queue state mein nahi rehti — dono taraf ek hi jagah."""
    if not isinstance(state, dict):
        return state
    jobs, seen = [], set()
    for container in ("generation_jobs", "generationQueue"):
        items = state.get(container)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            if item.get("id") in seen:
                continue
            seen.add(item.get("id"))
            # App job mein status aur generation_status dono rakhta hai;
            # purana job sirf status wala ho toh wahi haal ban jaye.
            if not item.get("generation_status") and item.get("status"):
                item["generation_status"] = item["status"]
            jobs.append(item)
    state["generation_jobs"] = jobs
    state.pop("generationQueue", None)
    # Ledger/registry purane state mein na hon toh khaali se shuru —
    # ye load-boundary hai; novelty_gate khud missing ledger par
    # blocked hi rahega (kharab type yahan theek nahi hoga).
    # noveltyLedger missing = missing hi rahega (khaali bana kar
    # novelty gate ko dhokha nahi) — gate NOVELTY_CHECK_BLOCKED dega.
    if "assetRegistry" not in state:
        state["assetRegistry"] = []
    return state


def lifecycle_of(status, item=None):
    """Queued/Running/Generated/Ready/Blocked — app ke saath ek naam."""
    raw = str(status or "")
    if raw.upper() in ("WAITING_FOR_FREE_QUOTA", "WAITING_FOR_FREE_GPU"):
        return raw.upper()  # quota wait lifecycle mein saaf dikhega
    st = raw.lower()
    if st == "blocked":
        return "blocked"
    if st == "running":
        return "running"
    if st == "queued":
        return "queued"
    if st == "rendered":
        return "rendered"      # file bani, upload baaki/fail — retry
    if st == "uploaded":
        return "uploaded"      # cloud par hai, READY baaki
    if st == "done":
        if item and item.get("status") == "READY":
            return "ready"
        if item and (item.get("media_url") or item.get("video_url")
                     or item.get("audio_url")):
            return "uploaded"
        return "generated"
    return st


def _stale_running(item, now=None):
    """Crash/timeout par 'running' atka job hamesha ke liye mara nahi:
    started_at 3 ghante se purana (ya hai hi nahi) toh dobara queued."""
    import datetime
    raw = str(item.get("started_at") or "")
    if not raw:
        return True
    try:
        started = datetime.datetime.fromisoformat(
            raw.replace("Z", "+00:00"))
        if started.tzinfo is None:
            started = started.replace(tzinfo=datetime.timezone.utc)
        current = now or datetime.datetime.now(datetime.timezone.utc)
        return (current - started).total_seconds() > 3 * 3600
    except ValueError:
        return True


def mark_job_running(state, job_id, now=None):
    """Job shuru hote hi Running state mein likho (nightly ise turant
    upsert karta hai, app sync par Running dikhega — Queued par atka
    jhooth nahi). Jude post par bhi wahi haal."""
    return apply_job_result(state, job_id, {
        "generation_status": "running", "generation_error": "",
        "started_at": _now_iso(now), "_keep_generated_at": True}, now=now)


def _free_provider_ready(job, env=None):
    """Resume se pehle free provider pakka: gaana=Kaggle/HF chaabi,
    baaki=koi free chaabi. Na ho toh WAITING hi rahe, queue nahi."""
    import os
    env = os.environ if env is None else env
    kind = str(job.get("generation_kind") or "")
    if kind in ("song", "song_reel"):
        return bool(env.get("KAGGLE_KEY") or env.get("HF_TOKEN"))
    return any(env.get(k) for k in ("GROQ_API_KEY","GEMINI_API_KEY",
               "CLOUDFLARE_API_TOKEN","NVIDIA_API_KEY","HF_TOKEN"))

def resume_waiting(state, job_id, env=None):
    """WAITING job explicit resume — ek hi baar. Dobara resume
    (already queued/done) duplicate nahi banayega, no-op."""
    normalize_generation_jobs(state)
    for job in state.get("generation_jobs") or []:
        if isinstance(job, dict) and job.get("id") == job_id:
            if str(job.get("generation_status") or "").upper() in (
                    "WAITING_FOR_FREE_GPU", "WAITING_FOR_FREE_QUOTA"):
                if not _free_provider_ready(job, env):
                    return {"ok": False, "resumed": False,
                            "wajah": "free provider chaabi nahi — WAITING hi rahega"}
                job["generation_status"] = "queued"
                job["generation_lifecycle"] = "queued"
                return {"ok": True, "resumed": True}
            return {"ok": True, "resumed": False,
                    "wajah": "job waiting mein nahi — duplicate resume band"}
    return {"ok": False, "resumed": False, "wajah": "job nahi mila"}

def find_queued_jobs(state):
    """Queued kaam uthao: pehle generation_jobs (canonical), phir woh
    post jiska job nahi hai. Post + uska job dono queued hon toh kaam
    ek hi baar chalega. Job mein script/kind na ho toh jude post se
    bhar diya jata hai (purane app job mein sirf title/channel tha).
    Wapas: [{'container':..., 'item':...}] — item asal state ka hai,
    result apply_job_result se likho."""
    out = []
    if not isinstance(state, dict):
        return out
    normalize_generation_jobs(state)
    posts = {p.get("id"): p for p in state.get("posts") or []
             if isinstance(p, dict)}
    queued_post_ids, seen_ids, seen_post_ids = set(), set(), set()
    for job in state["generation_jobs"]:
        if job.get("generation_status") == "running" and _stale_running(job):
            job["generation_status"] = "queued"
            job["generation_lifecycle"] = "queued"
            job["generation_error"] = ("pichhla run Running par atka tha "
                                       "(crash/timeout) — dobara queue")
        if job.get("generation_status") == "rendered" and \
                int(job.get("retry_count") or 0) < 3:
            job["generation_status"] = "queued"   # upload retry: dobara render+upload
            job["generation_lifecycle"] = "queued"
        # WAITING_* auto-requeue BAND: quota/GPU pakka khula ho tab
        # explicit resume (status queued) par hi chalega — har nightly
        # uthakar quota jalana band.
        if job.get("generation_status") != "queued":
            continue
        if job.get("id") in seen_ids:
            continue
        if job.get("post_id") and job.get("post_id") in seen_post_ids:
            continue  # ek post ka dusra queued job = duplicate, band
        seen_ids.add(job.get("id"))
        if job.get("post_id"):
            seen_post_ids.add(job.get("post_id"))
        post = posts.get(job.get("post_id"))
        if post is not None:
            queued_post_ids.add(post.get("id"))
            for field in ("title", "script", "description", "caption",
                          "channel", "generation_kind", "lyrics", "lines",
                          "topic", "hook_line", "hook_id",
                          "thumbnail_title", "image_prompt", "reel_kind"):
                if not job.get(field) and post.get(field):
                    job[field] = post[field]
        out.append({"container": "generation_jobs", "item": job})
    for post in state.get("posts") or []:
        if not isinstance(post, dict):
            continue
        if post.get("generation_status") == "running" \
                and _stale_running(post):
            post["generation_status"] = "queued"
            post["generation_lifecycle"] = "queued"
        # WAITING_* post bhi auto-requeue nahi hoga (upar wala niyam).
        if post.get("generation_status") != "queued":
            continue
        if post.get("id") in queued_post_ids or post.get("id") in seen_ids:
            continue                    # iska job pehle hi uth chuka hai
        seen_ids.add(post.get("id"))
        out.append({"container": "posts", "item": post})
    return out


def apply_job_result(state, job_id, result, now=None):
    """Job ka nateeja usi jagah wapas likho jahan se utha tha, aur jude
    hue dusre hisse par bhi: job chala toh job + uska post (post_id),
    post chala toh post + uske job. Warna ek hissa 'queued' reh jata
    aur agle nightly wahi kaam dobara chalta.
    result: {generation_status, media_url, generation_error, ...}.
    Post par analysisNote mein ek saaf line bhi (purani nightly
    generation line badal kar, duplicate nahi)."""
    st = state
    normalize_generation_jobs(st)
    status = result.get("generation_status") or "blocked"
    note_bits = [status]
    if result.get("route"):
        note_bits.append(f"route: {result['route']}")
    if result.get("media_url"):
        note_bits.append(result["media_url"])
    elif result.get("artifact"):
        note_bits.append(f"artifact: {result['artifact']}")
    if result.get("generation_note"):
        note_bits.append(str(result["generation_note"])[:300])
    if result.get("generation_error"):
        note_bits.append(str(result["generation_error"])[:300])
    note_line = f"{NOTE_PREFIX} {' — '.join(note_bits)}"
    # Jude hue id: job_id khud + job ka post + post ke job
    target_ids = {job_id}
    for job in st.get("generation_jobs") or []:
        if not isinstance(job, dict):
            continue
        if job.get("id") == job_id and job.get("post_id"):
            target_ids.add(job["post_id"])
        if job.get("post_id") == job_id:
            target_ids.add(job.get("id"))
    touched = 0
    for container in JOB_CONTAINERS:
        items = st.get(container)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict) or item.get("id") not in target_ids:
                continue
            item["generation_status"] = status
            if result.get("started_at"):
                item["started_at"] = result["started_at"]
            elif status == "running" and not item.get("started_at"):
                item["started_at"] = _now_iso(now)
            if status in ("done", "blocked"):
                item["finished_at"] = _now_iso(now)
            if status == "rendered":
                item["rendered_at"] = _now_iso(now)
                item["retry_count"] = int(item.get("retry_count") or 0) + 1
                item["upload_status"] = "failed"
            if result.get("media_url") or result.get("video_url") \
                    or result.get("audio_url") or result.get("thumbnail_url"):
                item["uploaded_at"] = _now_iso(now)
                item["upload_status"] = "uploaded"
            item["generation_lifecycle"] = lifecycle_of(status, item)
            if container == "generation_jobs":
                item["status"] = status     # app ka dusra naam bhi wahi haal
            if result.get("media_url"):
                item["media_url"] = result["media_url"]
            for _f in ("media_bucket", "media_path", "media_expires_at"):
                if result.get(_f):
                    item[_f] = result[_f]
            # App player ke field: thumbnail/audio/video alag se bhi
            # (_cleanPost inhe rakhta hai; sirf media_url se thumbnail
            # poster nahi banta tha).
            for field in ("thumbnail_url", "audio_url", "video_url"):
                if result.get(field):
                    item[field] = result[field]
            if result.get("artifact"):
                item["generation_artifact"] = result["artifact"]
            if isinstance(result.get("song_outputs"), dict) and any(
                    isinstance(v, dict) and v.get("artifact")
                    for v in result["song_outputs"].values()):
                # Do MP4 ka hisaab state mein — runner-local file
                # path nahi, artifact/SHA/probe/URL hi jayega.
                item["song_outputs"] = {
                    k: {kk: v.get(kk) for kk in
                        ("platform", "kind", "aspect", "width",
                         "height", "artifact", "bytes",
                         "duration_sec", "sha256", "asset_id",
                         "media_url", "media_path", "upload_status",
                         "ok", "probe")}
                    for k, v in result["song_outputs"].items()
                    if isinstance(v, dict) and v.get("artifact")}
            item["generation_error"] = result.get("generation_error") or ""
            if not result.get("_keep_generated_at"):
                item["generated_at"] = _now_iso(now)
            if container == "posts":
                # Asal media ban gaya toh post Approval (READY) mein
                # jayega — pehle done job ke baad bhi post SCRIPT par
                # atka rehta tha, player dikhta hi nahi tha (14 Dec).
                # Thumbnail/photo done hona reel Ready hona NAHI hai:
                # READY sirf asal video/audio par (kind jaanch ke saath).
                _kind = str(result.get("kind")
                            or item.get("generation_kind") or "").lower()
                if status == "done" and _kind not in ("thumbnail", "image") \
                        and (result.get("video_url")
                             or result.get("audio_url")
                             or (result.get("media_url")
                                 and _kind in ("reel", "song", "template", ""))) \
                        and item.get("status") in ("IDEA", "SCRIPT",
                                                   "MAKING", ""):
                    item["status"] = "READY"
                    item["generation_lifecycle"] = "ready"
                lines = [ln for ln in
                         str(item.get("analysisNote") or "").splitlines()
                         if not ln.startswith(NOTE_PREFIX)]
                lines.append(note_line)
                item["analysisNote"] = "\n".join(lines)
            touched += 1
    if status == "done":
        _ready_ids = {p.get("id") for p in st.get("posts") or []
                      if isinstance(p, dict) and p.get("status") == "READY"
                      and p.get("id") in target_ids}
        if _ready_ids:
            for job in st.get("generation_jobs") or []:
                if isinstance(job, dict) and job.get("id") in target_ids:
                    job["generation_lifecycle"] = "ready"
    st["updatedAt"] = _now_iso(now)
    return touched


def renew_signed_urls(state, signer, now=None, within_hours=48):
    """Signed URL expiry se pehle bucket/path se renew karo.

    signer(bucket, object_path) -> {url} ya {error}. Bucket/path na ho
    toh item chhua nahi jata (purana URL hi sach hai, naya jhooth nahi).
    Ek hi path ke saare post/job ek saath naye URL par jate hain."""
    import datetime as _dt
    now = now or _dt.datetime.now(_dt.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=_dt.timezone.utc)
    horizon = now + _dt.timedelta(hours=within_hours)
    renewed, failed, skipped = 0, [], 0
    cache = {}
    for container in JOB_CONTAINERS:
        for item in state.get(container) or []:
            if not isinstance(item, dict):
                continue
            bucket = str(item.get("media_bucket") or "")
            path = str(item.get("media_path") or "")
            if not path or ".." in path or path.startswith("/"):
                if item.get("media_url"):
                    skipped += 1
                continue
            exp_raw = str(item.get("media_expires_at") or "")
            try:
                exp = _dt.datetime.fromisoformat(
                    exp_raw.replace("Z", "+00:00"))
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=_dt.timezone.utc)
            except ValueError:
                exp = None      # expiry anjaan = renew karke pakka karo
            if exp is not None and exp > horizon and item.get("media_url"):
                continue
            key = (bucket, path)
            if key not in cache:
                try:
                    cache[key] = signer(bucket, path) or {}
                except Exception as e:  # noqa: BLE001
                    cache[key] = {"error": str(e)[:200]}
            got = cache[key]
            if got.get("url"):
                item["media_url"] = got["url"]
                # Kind wala player field bhi wahi purana signed URL
                # rakhta tha — use bhi badlo warna player expire hoga.
                for _f in ("video_url", "audio_url", "thumbnail_url"):
                    if item.get(_f) and "token=" in str(item[_f]):
                        item[_f] = got["url"]
                item["media_expires_at"] = (
                    now + _dt.timedelta(days=7)).isoformat()
                renewed += 1
            else:
                failed.append({"id": item.get("id"),
                               "error": str(got.get("error") or
                                            "signed URL nahi bana")[:200]})
    return {"renewed": renewed, "failed": failed, "skipped_no_path": skipped}
