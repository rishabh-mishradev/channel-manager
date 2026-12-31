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

CAS likhai (Defect 6, 15 Dec 2026): upsert andha merge-duplicates
nahi hai. Row maujood ho toh ek hi atomic PATCH
`app_state?id=eq.<row>&updated_at=eq.<padha-hua-token>` jata hai —
Postgres mein ye ek UPDATE ... WHERE hai, sachcha compare-and-swap,
read-compare-upsert nahi. Token updated_at hai; hamari likhai
microsecond precision + fetched token se sakht aage hoti hai taaki
app ki millisecond likhai se takkar na ho. Zero row wapas = doosre
writer ne beech mein likha: pinned row dobara padho, three-way
rebase karo (postingFinalOk hamesha fresh/owner wala, id-list item
field-wise merge, usage delta merge, nightly* local, baaki takkar
par fresh + note), caller ke state dict ko wahin sync karo, zyada
se zyada 3 retry, phir SupabaseConflictError — andha overwrite
kabhi nahi. Row hi na ho toh insert-if-absent
(ignore-duplicates + representation); race mein koi aur row bana
de toh wahi rebase raasta. Row delete ho jaye toh conflict error,
chup-chaap dobara nahi banti. Kami sach: app (app.js) ab bhi blind
upsert karta hai — ye CAS nightly ko app ka data kuchalne se rokta
hai, app ko nightly ka data kuchalne se nahi; uske liye app-side
CAS ya version column + RPC chahiye hoga (schema migration Rishabh
ka SQL-editor kadam hai, abhi nahi hua).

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
import collections.abc
import datetime
import hashlib
import ipaddress
import json
import os
import re
import socket
import sys
import time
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


def _known_channel(ch):
    """Cycle132: pack/state se aaya channel dict/list ho toh
    `ch in CHANNEL_NAMES` unhashable crash karta tha aur poora
    merge_pack gir jata tha. Sirf asal string channel hi jaana-
    pehchana; baaki sab unknown jaisa (post/hook nahi, crash nahi)."""
    return isinstance(ch, str) and ch in CHANNEL_NAMES
LEGACY_STATE_ID = "rishabh"   # purani row; app migration ke liye padhta hai
STATE_ID = LEGACY_STATE_ID    # purana naam, bahar ke code ke liye
JOB_CONTAINERS = ("generation_jobs", "posts")  # canonical pehle
NOTE_PREFIX = "Generation (nightly):"
_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")

class SupabaseConflictError(RuntimeError):
    """CAS conflict: doosre writer ne row badal di aur bounded
    rebase-retry ke baad bhi likhai nahi hui. RuntimeError ka
    subclass hai taaki purane caller (except Exception/RuntimeError)
    waise hi chalein; andha overwrite kabhi nahi hota."""


_MAX_RESPONSE_BYTES = 5 * 1024 * 1024   # 5 MiB cap (likhai budget)
# A5: padhne ka cap bada — state 5MiB paar ho toh fetch hi fail
# hokar prune tak pahunch kabhi nahi hoti thi (deadlock).
# 16MiB tak padho, fetch par prune, likhai 4MiB budget par.
_MAX_FETCH_BYTES = 16 * 1024 * 1024
_CAS_MAX_RETRIES = 3
_MAX_FILE_BYTES = 500 * 1024 * 1024      # 500 MiB upload cap

# Run #94 jad: statement timeout (Postgres 57014) par ek bhi retry
# nahi tha — approval_ready=5 bana par sync fail se Approval tak
# kuch nahi pahuncha. Cancelled statement commit nahi hota, isliye
# wahi CAS token par bounded retry surakshit hai. Sirf 57014 par
# retry hoga, har 500 par nahi (asal galti chhupani nahi hai).
_STATEMENT_TIMEOUT_MAX_RETRIES = 3
_STATEMENT_TIMEOUT_BACKOFF_SEC = (2, 5, 10)
_sleep = time.sleep   # test isse badal kar backoff band kar sakta hai


def _is_statement_timeout(status, text):
    """Postgres 57014 (canceling statement due to statement timeout)
    hi retryable hai; baaki HTTP galti turant fail-closed rahegi."""
    body = str(text or "")
    if status in (408, 504):
        return True
    if status == 400 and body.startswith("net error:") and any(
            s in body.lower() for s in ("timed out", "timeout",
                                         "connection reset",
                                         "temporarily unavailable")):
        return True
    if status not in (500, 503):
        return False
    return "57014" in body or "statement timeout" in body.lower()


def _compact_body(payload):
    """Body bilkul waisi jaisi prune size naapta hai (compact UTF-8).
    Default json.dumps Hindi ko \\uXXXX bana kar body ko naape hue
    size se kahin bada kar deta tha — Run #94 timeout ki ek jad."""
    def _clean(o):
        if isinstance(o, str):
            return o.encode("utf-8", "replace").decode("utf-8")
        if isinstance(o, dict):
            return {_clean(k): _clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [_clean(v) for v in o]
        return o
    return json.dumps(_clean(payload), ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")

_RESERVED_IP_NETWORKS = (
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.0.0.0/24"),
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("198.18.0.0/15"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("224.0.0.0/4"),
    ipaddress.ip_network("240.0.0.0/4"),
    ipaddress.ip_network("255.255.255.255/32"),
)
_RESERVED_IPV6_NETWORKS = (
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("::/128"),
    ipaddress.ip_network("64:ff9b::/96"),
    ipaddress.ip_network("100::/64"),
    ipaddress.ip_network("2001:db8::/32"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("ff00::/8"),
)


def _is_public_ip(ip):
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if addr.version == 4:
        return not any(addr in net for net in _RESERVED_IP_NETWORKS)
    return not any(addr in net for net in _RESERVED_IPV6_NETWORKS)


def _normalize_ip_literal(host):
    """Hex/decimal/octal IPv4 roop ko ipaddress object mein badlo.

    Nahi ban paya -> None. Dotted roop sirf 4 hisse wala; leading-zero
    wala hissa octal hi mana jata hai (08/09 wala nakli roop None,
    caller use numeric samajh kar band karta hai).
    """
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        pass  # C49:PARSE-GUARD
    if "." in host and re.fullmatch(r"[0-9a-fA-F.xX]+", host):
        parts = host.split(".")
        if len(parts) == 4:
            nums = []
            for p in parts:
                if re.fullmatch(r"0[xX][0-9a-fA-F]+", p):
                    nums.append(int(p, 16))
                elif len(p) > 1 and p.startswith("0"):
                    if not re.fullmatch(r"0[0-7]+", p):
                        return None
                    nums.append(int(p, 8))
                elif re.fullmatch(r"[0-9]+", p):
                    nums.append(int(p, 10))
                else:
                    return None
            if all(0 <= n <= 255 for n in nums):
                return ipaddress.ip_address(
                    ".".join(str(n) for n in nums))
            return None
    for pattern, base in ((r"0[xX][0-9a-fA-F]+", 16),
                          (r"0[0-7]+", 8),
                          (r"[0-9]+", 10)):
        if re.fullmatch(pattern, host):
            val = int(host, base)
            if 0 <= val <= 0xFFFFFFFF:
                return ipaddress.ip_address(val)
            return None
    return None


def _looks_numeric_ip(host):
    """Saare hisse number/hex hon toh ye DNS naam nahi, IP roop hai
    (127.1, 999.1.1.1 jaisi shorthand DNS bankar na nikle)."""
    return all(re.fullmatch(r"0[xX][0-9a-fA-F]+|[0-9]+", part)
               for part in host.split("."))


def _validate_url_host(url, env=None):
    """https + saaf host jaanch, DNS nahi (offline/TOCTOU se bacho).

    IP-literal host private/reserved ho toh band; naam wala host
    syntax se jaancha jata hai, asal connection urllib karega.
    Hex/decimal/octal IPv4 roop, IPv6-mapped loopback, galat port
    sab yahin band hote hain.
    """
    try:
        parsed = urllib.parse.urlparse(url)
        scheme, username, password = (parsed.scheme, parsed.username,
                                      parsed.password)
        port = parsed.port
        host = (parsed.hostname or "").lower().rstrip(".")
    except Exception:
        return False
    if scheme != "https" or username or password:
        return False
    if port is not None and not 1 <= port <= 65535:
        return False
    if not host or host in ("localhost", "localhost.localdomain") \
            or host.endswith(".localhost") or host.endswith(".local"):
        return False
    if any(c in host for c in " \t\r\n\x00_"):
        return False
    addr = _normalize_ip_literal(host)
    if addr is None:
        if _looks_numeric_ip(host):
            return False
        # DNS naam: label-level jaanch
        return all(
            1 <= len(label) <= 63
            and re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?", label)
            for label in host.split("."))
    if addr.version == 6 and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return _is_public_ip(addr)


_BIDI_FORMAT_CONTROLS = frozenset(map(ord,
    "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
    "\u200b\u200e\u200f\u061c\ufeff"))
# Devanagari ZWJ (U+200D) / ZWNJ (U+200C) jaan-boojh kar ismein nahi.


def _safe_path_component(path):
    """Object path: slash wale segment chalenge, traversal nahi.
    Percent-encoding, query/fragment, bidi/format control band."""
    if not isinstance(path, str) or not path or len(path) > 1024:
        return False
    if "\\" in path or path.startswith("/") or path.endswith("/"):
        return False
    if any(c in path for c in "%?#"):
        return False
    if any(ord(c) < 32 or ord(c) == 127
           or ord(c) in _BIDI_FORMAT_CONTROLS for c in path):
        return False
    return all(seg not in ("", ".", "..") for seg in path.split("/"))


def _safe_filename_component(name):
    """CRLF/null/separator/length cap ke saath hidden file (.env,
    .., .) aur bidi/format control bhi band. ZWJ chalega."""
    if not isinstance(name, str) or not name:
        return False
    if any(c in name for c in ("\n", "\r", "\x00", "/", "\\")):
        return False
    if len(name) > 255:
        return False
    if name.startswith("."):
        return False
    if any(ord(c) < 32 or ord(c) == 127
           or ord(c) in _BIDI_FORMAT_CONTROLS for c in name):
        return False
    return True


def _safe_json_string(value, max_len=200000):
    """String banao, control + bidi/format control hatao.
    Devanagari ZWJ aur aam Hindi/English barkarar."""
    if not isinstance(value, str):
        value = str(value)
    if len(value) > max_len:
        value = value[:max_len]
    out = []
    for ch in value:
        code = ord(ch)
        if code < 32 and ch not in ("\t", "\n", "\r"):
            continue
        if 127 <= code <= 159:
            continue
        if code in _BIDI_FORMAT_CONTROLS:
            continue
        out.append(ch)
    return "".join(out)


def _now_iso(now=None):
    # Cycle131: malformed now (int/list/dict/bool/garbage string/
    # datetime object) pehle verbatim state mein likh jata tha —
    # finished_at/generated_at/updatedAt kharab, datetime par JSON
    # serialisation crash, merge_pack ka [:10] int par crash.
    # Sirf asal ISO string (simulated clock) ya datetime chalega.
    if isinstance(now, datetime.datetime):
        dt = now if now.tzinfo is not None else now.replace(
            tzinfo=datetime.timezone.utc)
        return dt.astimezone(datetime.timezone.utc).isoformat(
            timespec="seconds").replace("+00:00", "Z")
    if isinstance(now, str) and now.strip():
        parsed = _parse_ts(now)
        if parsed is not None:
            text = now.strip()
            if "T" not in text and " " not in text:
                # date-only: aadhi raat UTC ISO banao, "2026-12-16Z"
                # jaisa invalid roop state mein na jaye
                return parsed.isoformat(timespec="seconds").replace(
                    "+00:00", "Z")
            if not re.search(r"(Z|[+-]\d{2}:?\d{2})$", text):
                text += "Z"   # naive string = UTC (Mercury tweak)
            return text
    return datetime.datetime.now(datetime.timezone.utc).isoformat(
        timespec="seconds").replace("+00:00", "Z")


def _parse_ts(value):
    """updated_at token -> aware datetime ya None. PostgREST
    '+00:00' aur app 'Z' dono chalein."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.datetime.fromisoformat(
            value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt


def _cas_now_iso(after=None):
    """CAS token: microsecond precision, fetched token se sakht
    aage, aur millisecond par khatm nahi (app new Date().toISOString()
    millisecond likhta hai — usi pal ki app likhai se token takkar
    na ho)."""
    now = datetime.datetime.now(datetime.timezone.utc)
    prev = _parse_ts(after)
    if prev is not None and now <= prev:
        now = prev + datetime.timedelta(microseconds=1)
    if now.microsecond % 1000 == 0:
        now += datetime.timedelta(microseconds=1)
    return now.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _usage_last(*values):
    # Cycle127: usage "last" str() laundering band — list/int/bool
    # literal ("['2026-...']"/"999999999"/"True") asal ISO date ko
    # lexicographic max mein hara kar store ho jata tha. Sirf asal
    # non-empty string hi last ban sakta hai.
    cands = [v.strip() for v in values
             if isinstance(v, str) and v.strip()]
    return max(cands) if cands else ""


def _merge_usage(base, local, fresh):
    """usage calls delta merge: fresh + (local - base), last max.
    calls kabhi negative nahi; bool/garbage calls 0 mana jata hai."""
    base = base if isinstance(base, dict) else {}
    local = local if isinstance(local, dict) else {}
    fresh = fresh if isinstance(fresh, dict) else {}
    result = copy.deepcopy(fresh)

    def _int_calls(value):
        if isinstance(value, bool):
            return 0
        try:
            return max(0, int(value))
        except (TypeError, ValueError, OverflowError):
            return 0

    def _calls_of(v):
        if isinstance(v, dict):
            return _int_calls(v.get("calls"))
        return _int_calls(v)
    for name, info in local.items():
        if isinstance(info, bool) or not isinstance(info, (dict, int)):
            continue
        delta = _calls_of(info) - _calls_of(base.get(name))
        cur = result.get(name) if isinstance(result.get(name), dict) else {}
        calls = max(0, _calls_of(result.get(name)) + delta)
        last = _usage_last(cur.get("last"),
                           info.get("last") if isinstance(info, dict)
                           else None)
        result[name] = {**cur, "calls": calls, "last": last}
    return result


def _valid_id_item(item):
    # Cycle123: id str() laundering band — 123/"123", True/"True"
    # takrate the, local item dab jata tha (JS mein ["p1"] asal p1
    # mein merge hota tha). Asal id hamesha non-empty string.
    # Malformed id = no-id item: bacha rahe, na merge na dabaye;
    # delete sirf asal string id par. _is_id_list gate waisa hi.
    return (isinstance(item, dict)
            and isinstance(item.get("id"), str) and item["id"] != "")


def _id_index(items):
    out = {}
    for item in items or []:
        if _valid_id_item(item):
            out[item["id"]] = item
    return out


def _merge_id_list(base, local, fresh, notes, key):
    """id wali list ka item-wise three-way merge. Order fresh ka,
    local ke naye item aakhir mein. Ek hi item ke alag field dono
    taraf badle hon toh dono bachein; ek hi field takraye toh
    fresh (owner/app) jeete + note. Delete-vs-edit par edit bache."""
    base_by = _id_index(base)
    local_by = _id_index(local)
    fresh_by = _id_index(fresh)
    result = []
    for item in fresh or []:
        if not _valid_id_item(item):
            result.append(copy.deepcopy(item))
            continue
        iid = item["id"]
        if iid not in local_by:
            if iid in base_by and item == base_by[iid]:
                continue  # local ne hataya, fresh ne chhua nahi
            if iid in base_by:
                notes.append(f"{key}[{iid}] delete-vs-edit: fresh rakha")
            result.append(copy.deepcopy(item))
            continue
        merged = {}
        b = base_by.get(iid) or {}
        loc, fre = local_by[iid], item
        for field in set(b) | set(loc) | set(fre):
            if loc.get(field) == b.get(field):
                if field in fre:
                    merged[field] = copy.deepcopy(fre[field])
            elif fre.get(field) == b.get(field) or loc.get(field) == fre.get(field):
                if field in loc:
                    merged[field] = copy.deepcopy(loc[field])
            else:
                if field in fre:
                    merged[field] = copy.deepcopy(fre[field])
                notes.append(f"{key}[{iid}].{field} takkar: fresh rakha")
        result.append(merged)
    for item in local or []:
        if not _valid_id_item(item):
            if item not in (base or []):
                result.append(copy.deepcopy(item))
            continue
        iid = item["id"]
        if iid in fresh_by:
            continue
        if iid in base_by and item == base_by[iid]:
            continue  # fresh ne hataya, local ne chhua nahi
        if iid in base_by:
            notes.append(f"{key}[{iid}] delete-vs-edit: local rakha")
        result.append(copy.deepcopy(item))
    return result


def _is_id_list(value):
    return isinstance(value, list) and all(
        isinstance(i, dict) and i.get("id") is not None for i in value)


_LEDGER_RANK = {"blocked": 0, "failed": 1, "attempting": 2,
                "outcome_unknown": 3, "posted": 4}


def merge_posting_ledger(*lists):
    """postingLedger union-merge: rank posted > outcome_unknown >
    attempting > failed > blocked — attempting/outcome_unknown
    kabhi ghate nahi, duplicate post ka darwaza band rahe.

    post_id sirf non-empty string. Nakli posted_url (javascript:,
    non-https, private host) saaf karke "" kar diya jata hai, par
    entry khud bachi rehti hai — entry drop karne se duplicate-post
    guard kamzor padta. Khaali/missing posted_url (attempting
    entry) bilkul chalega.
    """
    m = {}
    for lst in lists:
        for e in lst if isinstance(lst, list) else []:
            if not isinstance(e, dict):
                continue
            pid, plat, st = e.get("post_id"), e.get("platform"), e.get("status")
            # Cycle133: status list/dict (unhashable) ho toh
            # `st in _LEDGER_RANK` TypeError deta tha aur poora
            # CAS rebase gir jata tha. Malformed status = entry skip,
            # bilkul malformed post_id jaisa.
            if not isinstance(pid, str) or not pid.strip() \
                    or plat not in ("youtube", "instagram") \
                    or not isinstance(st, str) or st not in _LEDGER_RANK:
                continue
            entry = copy.deepcopy(e)
            entry["post_id"] = pid.strip()
            url = entry.get("posted_url")
            if url is None or (isinstance(url, str) and not url.strip()):
                pass  # khaali/missing URL: entry jaisi hai waisi
            elif not isinstance(url, str) \
                    or not url.strip().startswith("https://") \
                    or not _validate_url_host(url.strip()):
                entry["posted_url"] = ""
            else:
                entry["posted_url"] = url.strip()
            k = (entry["post_id"], plat)
            cur = m.get(k)
            if cur is None or _LEDGER_RANK[st] > _LEDGER_RANK[cur["status"]] or (
                    _LEDGER_RANK[st] == _LEDGER_RANK[cur["status"]]
                    and not cur.get("posted_url") and entry.get("posted_url")):
                m[k] = entry
    return list(m.values())


def _rebase_state(base, local, fresh, notes):
    """CAS conflict par local badlav fresh state par chadhao.
    postingFinalOk hamesha fresh (owner ka toggle, nightly kabhi
    nahi kholta); usage delta; id-list item merge; nightly* key
    par takkar mein local; baaki takkar par fresh + note. Koi key
    chup-chaap invent/drop nahi — generationQueue aakhir mein
    generation_jobs mein fold hoti hai, app ki queue khoyi nahi."""
    base = base if isinstance(base, dict) else {}
    local = local if isinstance(local, dict) else {}
    fresh = fresh if isinstance(fresh, dict) else {}
    result = {}
    _novelty_keys = ("noveltyLedger", "noveltyEvents",
                     "noveltyReservations")
    if any(k in base or k in local or k in fresh
           for k in _novelty_keys):
        try:
            try:
                from novelty_persistence import merge_novelty_keys
            except ImportError:
                from pipeline.novelty_persistence import (
                    merge_novelty_keys)
            _nb = {k: base.get(k) or [] for k in _novelty_keys}
            _nl = {k: local.get(k) or [] for k in _novelty_keys}
            _nf = {k: fresh.get(k) or [] for k in _novelty_keys}
            result.update(merge_novelty_keys(_nb, _nl, _nf, notes))
        except Exception as _ne:
            raise SupabaseConflictError(
                f"novelty merge fail-closed: {_ne}") from _ne
    # batch15: mediaFingerprints (photo/video/audio novelty registry)
    # union-merge — koi entry CAS takkar mein khoye nahi, warna repeat
    # content dobara pass ho jayega. Malformed = conflict fail-closed.
    # Phase B: effectCooldownLedger union-merge — CAS takkar mein
    # koi entry khoye nahi, warna band effect dobara chal jayega.
    if any("effectCooldownLedger" in src for src in (base, local, fresh)):
        _union, _seen = [], set()
        for src in (fresh, local, base):
            _reg = src.get("effectCooldownLedger")
            if _reg is None:
                continue
            # Cycle134: seq/at malformed (str/dict/list/bool/negative)
            # dict-check pass karke sort mein raw TypeError deta tha,
            # designed fail-closed ki jagah crash. Writer hamesha
            # seq int>=1, at int epoch likhta hai; seq None purana
            # _validate_ledger bhi maanta hai.
            def _seq_at_ok(e):
                if not isinstance(e, dict):
                    return False
                seq, at = e.get("seq"), e.get("at")
                if seq is not None and (isinstance(seq, bool)
                                        or not isinstance(seq, int)
                                        or seq < 0):
                    return False
                if at is not None and (isinstance(at, bool)
                                       or not isinstance(at, (int, float))
                                       or at != at
                                       or at in (float("inf"),
                                                 float("-inf"))):
                    return False
                return True
            if not isinstance(_reg, list) or not all(
                    _seq_at_ok(e) for e in _reg):
                raise SupabaseConflictError(
                    "effectCooldownLedger malformed — merge fail-closed")
            for _e in _reg:
                _k = json.dumps(_e, sort_keys=True, ensure_ascii=False,
                                default=str)
                if _k not in _seen:
                    _seen.add(_k)
                    _union.append(copy.deepcopy(_e))
        _union.sort(key=lambda e: (e.get("seq") or 0, e.get("at") or 0))
        result["effectCooldownLedger"] = _union[-1000:]
    if any("mediaFingerprints" in src for src in (base, local, fresh)):
        _union, _seen = [], set()
        for src in (fresh, local, base):
            _reg = src.get("mediaFingerprints")
            if _reg is None:
                continue
            if not isinstance(_reg, list) or not all(
                    isinstance(e, dict) for e in _reg):
                raise SupabaseConflictError(
                    "mediaFingerprints malformed — merge fail-closed")
            for _e in _reg:
                _k = json.dumps(_e, sort_keys=True, ensure_ascii=False,
                                default=str)
                if _k not in _seen:
                    _seen.add(_k)
                    _union.append(copy.deepcopy(_e))
        result["mediaFingerprints"] = _union
    # Cycle52 apply (16 Dec): photoPostSeenHashes union-merge —
    # CAS takkar mein hash khoya toh wahi photo dobara novelty pass
    # karegi. Malformed (list nahi / 64-hex lowercase nahi) =
    # fail-closed conflict, chup-chaap saaf nahi.
    if any("photoPostSeenHashes" in src for src in (base, local, fresh)):
        _union, _seen = [], set()
        for src in (fresh, local, base):
            _reg = src.get("photoPostSeenHashes")
            if _reg is None and "photoPostSeenHashes" not in src:
                continue
            if not isinstance(_reg, list) or not all(
                    isinstance(h, str)
                    and re.fullmatch(r"[0-9a-f]{64}", h)
                    for h in _reg):
                raise SupabaseConflictError(
                    "photoPostSeenHashes malformed — merge fail-closed")
            for _h in _reg:
                if _h not in _seen:
                    _seen.add(_h)
                    _union.append(_h)
        result["photoPostSeenHashes"] = _union[-1000:]
    # Chain audit 17 Dec: usedSeedTopics/assetRegistry id-list
    # nahi hain (topic/asset_id wale dict) — takkar par fresh
    # jeet-ta tha, local entry gayab, wahi topic/file dobara pass.
    for _ukey in ("usedSeedTopics", "assetRegistry"):
        if any(_ukey in src for src in (base, local, fresh)):
            _union, _seen = [], set()
            for src in (fresh, local, base):
                _reg = src.get(_ukey)
                if _reg is None:
                    continue
                if not isinstance(_reg, list) or not all(
                        isinstance(e, dict) for e in _reg):
                    raise SupabaseConflictError(
                        f"{_ukey} malformed — merge fail-closed")
                for _e in _reg:
                    _k = json.dumps(_e, sort_keys=True,
                                    ensure_ascii=False, default=str)
                    if _k not in _seen:
                        _seen.add(_k)
                        _union.append(copy.deepcopy(_e))
            result[_ukey] = _union[-6000:]
    # A23: ledger takkar par fresh-jeet se quota ginati peeche
    # jaati thi / quarantine-diversity entry kho jati thi.
    # provider_usage_ledger: ek hi din ho toh usage delta merge +
    # recorded_ids union; alag din ho toh nayi tarih jeete.
    # noveltyQuarantine/sceneDiversityLedger: union, koi entry na khoye.
    if any("provider_usage_ledger" in src
           for src in (base, local, fresh)):
        _b = base.get("provider_usage_ledger")
        _l = local.get("provider_usage_ledger")
        _f = fresh.get("provider_usage_ledger")
        _b = _b if isinstance(_b, dict) else {}
        _l = _l if isinstance(_l, dict) else {}
        _f = _f if isinstance(_f, dict) else {}
        _dates = [str(x.get("date") or "") for x in (_b, _l, _f)]
        _newest = max(_dates) if _dates else ""
        if _l.get("date") == _newest and _f.get("date") == _newest \
                and _newest:
            _merged = copy.deepcopy(_f)
            _merged["usage"] = _merge_usage(
                _b.get("usage") if _b.get("date") == _newest else {},
                _l.get("usage"), _f.get("usage"))
            _ids = []
            for _src in (_f, _l):
                for _i in _src.get("recorded_ids") or []:
                    if isinstance(_i, str) and _i not in _ids:
                        _ids.append(_i)
            _merged["recorded_ids"] = _ids[-2000:]
            result["provider_usage_ledger"] = _merged
        else:
            _win = _l if str(_l.get("date") or "") >= \
                str(_f.get("date") or "") else _f
            if _win:
                result["provider_usage_ledger"] = copy.deepcopy(_win)
        notes.append("provider_usage_ledger takkar: delta/union merge")
    for _ukey2 in ("noveltyQuarantine", "sceneDiversityLedger"):
        if any(_ukey2 in src for src in (base, local, fresh)):
            _union2, _seen2 = [], set()
            for _src in (fresh, local, base):
                _reg2 = _src.get(_ukey2)
                if not isinstance(_reg2, list):
                    continue
                for _e2 in _reg2:
                    _k2 = json.dumps(_e2, sort_keys=True,
                                     ensure_ascii=False, default=str)
                    if _k2 not in _seen2:
                        _seen2.add(_k2)
                        _union2.append(copy.deepcopy(_e2))
            result[_ukey2] = _union2[-1000:]
    for key in set(base) | set(local) | set(fresh):
        if key in _novelty_keys and key in result:
            continue
        if key in ("provider_usage_ledger", "noveltyQuarantine",
                   "sceneDiversityLedger") and key in result:
            continue
        if key in ("mediaFingerprints", "effectCooldownLedger",
                   "photoPostSeenHashes", "usedSeedTopics",
                   "assetRegistry"):
            continue  # upar union-merge ho chuka
        if key in ("postingLedger", "publishLedger"):
            continue  # neeche union-merge; publishLedger store nahi hai
        if key == "postingFinalOk":
            if key in fresh:
                result[key] = copy.deepcopy(fresh[key])
            continue
        b, loc, fre = base.get(key), local.get(key), fresh.get(key)
        if loc == b:
            if key in fresh:
                result[key] = copy.deepcopy(fre)
            continue
        if fre == b or loc == fre:
            if key in local:
                result[key] = copy.deepcopy(loc)
            continue
        # dono taraf badla, alag-alag
        if key == "usage":
            result[key] = _merge_usage(b, loc, fre)
        elif _is_id_list(b or []) and _is_id_list(loc or []) and _is_id_list(fre or []):
            result[key] = _merge_id_list(b, loc, fre, notes, key)
        elif key.startswith("nightly"):
            if key in local:
                result[key] = copy.deepcopy(loc)
            notes.append(f"{key} takkar: nightly local rakha")
        else:
            if key in fresh:
                result[key] = copy.deepcopy(fre)
            notes.append(f"{key} takkar: fresh rakha")
    if any(k in base or k in local or k in fresh
           for k in ("postingLedger", "publishLedger")):
        _legacy = [k for src in (base, local, fresh)
                   for k in (src.get("publishLedger") or {})
                   ] if any(isinstance(src.get("publishLedger"), dict)
                            for src in (base, local, fresh)) else []
        if _legacy:
            notes.append(
                f"publishLedger legacy {len(_legacy)} key — entry "
                "nahi bani (post_id nahi hai), postingLedger hi sach")
        result["postingLedger"] = merge_posting_ledger(
            base.get("postingLedger"), local.get("postingLedger"),
            fresh.get("postingLedger"))
    if "generationQueue" in result:
        normalize_generation_jobs(result)
    return result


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

    def _ts_key(r):
        # Timezone-aware tulna (+05:30 wali purani row Z wali nayi
        # row se upar na chune); malformed updated_at sabse purana.
        ts = _parse_ts(r.get("updated_at"))
        if ts is None:
            return datetime.datetime.min.replace(
                tzinfo=datetime.timezone.utc)
        return ts

    by_newest = sorted(rows, key=_ts_key, reverse=True)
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


_SENSITIVE_ENV_SUBSTRINGS = (
    "KEY", "SECRET", "TOKEN", "PASSWORD", "AUTH", "COOKIE",
    "PRIVATE", "CREDENTIAL", "DATABASE_URL", "DSN", "SESSION",
    "BEARER",
)


def _secret_values(env=None):
    env = env if env is not None else os.environ
    vals = set()
    for k, v in env.items():
        if any(t in k.upper() for t in _SENSITIVE_ENV_SUBSTRINGS):
            if v:
                vals.add(str(v))
    return vals


def redact(text, env=None):
    """Kisi bhi error/log text se secret value hata do (belt + braces)."""
    _, key, _ = config(env)
    out = str(text)
    if key:
        out = out.replace(key, "<redacted>")
    for secret in _secret_values(env):
        if secret and secret != key:
            out = out.replace(secret, "<redacted>")
    # scrub common token query params
    out = re.sub(r"([?&](?:token|apikey|access_token|sig)=)[^&\s]+",
                 r"\1<redacted>", out)
    # Bearer/ApiKey headers in text
    out = re.sub(r"(?i)(bearer|apikey)\s+[A-Za-z0-9._~+/-]+",
                 r"\1 <redacted>", out)
    # api_key: <value> / password=... style
    out = re.sub(
        r"(?i)(api[_-]?key|apikey|access[_-]?token|auth[_-]?token"
        r"|secret|password)\s*[:=]\s*\S+",
        r"\1=<redacted>", out)
    # gsk_ / ghp_ pehchaan wale token
    out = re.sub(r"(?:gsk_|ghp_)[A-Za-z0-9._-]+", "<redacted>", out)
    # URL userinfo: scheme://user:pass@host
    out = re.sub(r"(?i)([a-z][a-z0-9+.-]*://)[^/\s@]+@",
                 r"\1<redacted>@", out)
    # JWT
    out = re.sub(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",
                 "<redacted>", out)
    return out


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Redirect handler that blocks non-HTTPS, private hosts, and
    strips Authorization on cross-host redirects."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            return None  # refuse redirect to http
        new_parsed = urllib.parse.urlparse(newurl)
        if not _validate_url_host(newurl):
            return None
        old_host = urllib.parse.urlparse(req.full_url).hostname
        if old_host and old_host != new_parsed.hostname:
            # Cross-host: strip sensitive headers
            req.remove_header("Authorization")
            req.remove_header("apikey")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _SameHostRedirectHandler(_SafeRedirectHandler):
    """Signed object downloads must not forward their URL to another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            old = urllib.parse.urlsplit(req.full_url)
            new = urllib.parse.urlsplit(newurl)
            same_host = (new.scheme == "https"
                         and old.hostname == new.hostname
                         and old.port == new.port)
        except ValueError:
            return None
        if not same_host:
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _limited_read(response, max_bytes=_MAX_FETCH_BYTES):
    chunks = []
    total = 0
    while True:
        block = response.read(min(65536, max_bytes - total + 1))
        if not block:
            break
        chunks.append(block)
        total += len(block)
        if total > max_bytes:
            raise RuntimeError("response too large")
    return b"".join(chunks)


def _default_opener(method, url, headers, body):
    """HTTP client with redirect safety, response cap, and timeout."""
    if not _validate_url_host(url):
        return 400, "blocked: non-public URL"
    req = urllib.request.Request(url, data=body, headers=headers,
                                 method=method)
    opener = urllib.request.build_opener(_SafeRedirectHandler())
    try:
        with opener.open(req, timeout=60) as r:
            data = _limited_read(r)
            return r.status, data.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        data = _limited_read(e)
        return e.code, data.decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        return 400, f"net error: {redact(str(e))}"


class SupabaseState:
    """app_state REST client. opener test ke liye inject hota hai:
    opener(method, url, headers, body_bytes) -> (status, text)."""

    def __init__(self, env=None, opener=None):
        self.env = env if env is not None else os.environ
        self.url, self._key, explicit = config(self.env)
        # Validate URL early: must be https and public host
        if not self.url or not _validate_url_host(self.url, self.env):
            self.url = ""
            self._key = ""
            explicit = None
        # state_id fetch/upsert par pakka hota hai; env wali row pehle se
        # pakki hai. row_source summary ke liye (env/user-id/legacy...).
        self.state_id = explicit or None
        self.row_source = "env" if explicit else None
        self._fetched_data = None
        self._fetched_updated_at = None   # CAS token (padha hua)
        self._row_exists = False
        if callable(opener):
            self.opener = opener
        else:
            self.opener = _default_opener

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

    def _call_opener(self, method, url, headers, body):
        # Invalid/blocked base URL par opener ko haath hi nahi lagta;
        # opener exception bhi redact hokar hi bahar jata hai.
        if not self.url or not _validate_url_host(url, self.env):
            raise RuntimeError("Supabase URL blocked ya missing hai")
        try:
            return self.opener(method, url, headers, body)
        except Exception as e:
            raise RuntimeError(redact(str(e), self.env)) from None

    def _signed_object_digest(self, signed_url, expected_size):
        """Stream signed object bytes and return their size and SHA-256."""
        digest = hashlib.sha256()
        total = 0

        def consume(response):
            nonlocal total
            while True:
                block = response.read(min(65536, expected_size - total + 1))
                if not block:
                    break
                total += len(block)
                if total > expected_size:
                    return False
                digest.update(block)
            return True

        if self.opener is not _default_opener:
            try:
                status, body = self._call_opener(
                    "GET", signed_url, {"Accept": "application/octet-stream"},
                    None)
            except Exception as exc:  # noqa: BLE001 — caller retries bounded
                return None, None, redact(
                    f"remote byte read-back request failed: {exc}", self.env)
            if status != 200:
                return None, None, f"remote byte read-back HTTP {status}"
            if not isinstance(body, (bytes, bytearray, memoryview)):
                return None, None, "remote byte read-back was not binary"
            body = bytes(body)
            if len(body) != expected_size:
                return len(body), None, "remote byte count mismatch"
            digest.update(body)
            return len(body), digest.hexdigest(), ""

        request = urllib.request.Request(
            signed_url, headers={"Accept": "application/octet-stream"},
            method="GET")
        opener = urllib.request.build_opener(_SameHostRedirectHandler())
        try:
            with opener.open(request, timeout=60) as response:
                if response.status != 200:
                    return None, None, (
                        f"remote byte read-back HTTP {response.status}")
                if not consume(response):
                    return total, None, "remote byte count mismatch"
        except urllib.error.HTTPError as exc:
            return None, None, f"remote byte read-back HTTP {exc.code}"
        except Exception as exc:  # noqa: BLE001 — caller retries bounded
            return None, None, redact(
                f"remote byte read-back failed: {type(exc).__name__}: "
                f"{exc}", self.env)
        if total != expected_size:
            return total, None, "remote byte count mismatch"
        return total, digest.hexdigest(), ""

    def _get_rows(self, params):
        q = urllib.parse.urlencode(params)
        url = f"{self.url}/rest/v1/app_state?{q}"
        status, text = self._call_opener(
            "GET", url, self._headers(), None)
        if status != 200:
            raise RuntimeError(redact(
                f"app_state padhna fail HTTP {status}: {text[:200]}",
                self.env))
        # Check for HTML or non-JSON
        if text.lstrip().startswith("<"):
            raise RuntimeError(redact(
                f"app_state padhna fail: HTML response", self.env))
        try:
            rows = json.loads(text or "[]")
        except (ValueError, TypeError):
            raise RuntimeError(redact(
                f"app_state padhna fail: bad JSON", self.env))
        return rows if isinstance(rows, list) else []

    def _resolve_row(self, force=False):
        """Sahi row pakki karo (ek hi baar network). Env row ho toh wahi
        padho; warna service role se saari rows list karke pick_state_row.
        Padhha data cache mein rehta hai taaki fetch dobara na mare.
        force=True cache ignore karke asal row dobara padhta hai (Run #79)."""
        if force:
            self._fetched_data = None
            self._fetched_updated_at = None
        if self._fetched_data is not None:
            return
        if self.row_source == "env":
            rows = self._get_rows(
                {"id": f"eq.{self.state_id}",
                 "select": "id,data,updated_at"})
            data = rows[0].get("data") if rows else None
            self._fetched_data = data if isinstance(data, dict) else {}
            self._row_exists = bool(rows)
            self._fetched_updated_at = (
                rows[0].get("updated_at") if rows else None)
            return
        # Egress jad-fix (1 Jan): pehle sirf id+updated_at (chhota),
        # phir chunav kram mein ek-ek row ka data - saari rows ka
        # poora data (har row 4MB tak) ek saath download NAHI.
        meta = self._get_rows(
            {"select": "id,updated_at",
             "order": "updated_at.desc"})
        meta = [r for r in meta if isinstance(r, dict)
                and str(r.get("id") or "").strip()]
        by_newest = sorted(meta, key=lambda r: _parse_ts(
            r.get("updated_at")) or datetime.datetime.min.replace(
            tzinfo=datetime.timezone.utc), reverse=True)
        user_rows = [r for r in by_newest
                     if _UUID_RE.match(str(r["id"]).strip())]
        legacy = next((r for r in by_newest
                       if str(r["id"]).strip() == LEGACY_STATE_ID), None)
        candidates = [(str(r["id"]).strip(), "user-id", r)
                      for r in user_rows]
        if legacy is not None:
            candidates.append((LEGACY_STATE_ID, "legacy", legacy))
        self.state_id, self.row_source, data = (
            LEGACY_STATE_ID, "legacy-fallback-new", {})
        picked = None
        for rid, source, mrow in candidates:
            rows = self._get_rows(
                {"id": f"eq.{rid}", "select": "id,data,updated_at"})
            row = rows[0] if rows else None
            if _row_has_data(row):
                self.state_id, self.row_source = rid, source
                data, picked = row["data"], mrow
                break
            if picked is None and source == "user-id":
                # Khaali user row hi hai toh wahi (pick_state_row niyam)
                self.state_id, self.row_source = rid, source
                data, picked = {}, mrow
            elif picked is None and source == "legacy" and not user_rows:
                self.state_id, self.row_source = rid, source
                data, picked = {}, mrow
        self._fetched_data = data if isinstance(data, dict) else {}
        self._row_exists = picked is not None
        self._fetched_updated_at = (
            picked.get("updated_at") if picked else None)

    def fetch(self, fresh=False):
        """State dict laao. Row na ho toh {} (pehli baar).

        fresh=True: cache ignore karke asal row dobara padho — cache
        ko 'verified' maan kar purana state aage na badhe (Run #79).
        """
        self._resolve_row(force=fresh is True)
        data = copy.deepcopy(self._fetched_data)
        # A5 recovery: bada state fetch par hi prune (protected safe)
        try:
            if _serialized_size(data) > _STATE_PRUNE_BUDGET_BYTES:
                self.last_prune = prune_state(data)
                self._fetched_data = copy.deepcopy(data)
        except Exception:
            pass  # C49:OPTIONAL-FEATURE
        return data

    def _parse_rows(self, text):
        if not (text or "").strip():
            return []
        try:
            rows = json.loads(text)
        except (ValueError, TypeError):
            raise RuntimeError(redact(
                "app_state likhna fail: bad JSON jawab", self.env))
        if not isinstance(rows, list):
            raise RuntimeError(redact(
                "app_state likhna fail: jawab list nahi", self.env))
        return rows

    def _refetch_pinned(self):
        """Conflict ke baad wahi pinned row dobara padho (row dobara
        chuni nahi jati). -> (data, updated_at, exists)."""
        rows = self._get_rows(
            {"id": f"eq.{self.state_id}",
             "select": "id,data,updated_at"})
        if not rows:
            return None, None, False
        data = rows[0].get("data")
        if not isinstance(data, dict):
            raise SupabaseConflictError(redact(
                "app_state conflict: fresh row ka data dict nahi, "
                "likhai roki", self.env))
        return data, rows[0].get("updated_at"), True

    def upsert(self, state):
        """CAS likhai. Bina fetch ke bhi galat row par nahi: pehle
        row pakki (pinned) karo. Conflict par pinned re-fetch +
        three-way rebase + bounded retry; caller ka state dict
        rebased roop mein wahin sync ho jata hai taaki agla
        on_status/persist purane snapshot se na takraye."""
        if not isinstance(state, dict):
            raise RuntimeError("state must be a dict")
        self._resolve_row()
        # Run #79: state 5 MiB response cap se pehle prune — warna ek din
        # fetch hi fail aur run shuru hi nahi hoga. Protected rows safe.
        self.last_prune = prune_state(state)
        notes = []
        retries = 0
        timeout_retries = 0
        while True:
            token = _cas_now_iso(self._fetched_updated_at)
            body = _compact_body(
                {"id": self.state_id, "data": state,
                 "updated_at": token})
            if not self._row_exists:
                # Insert-if-absent: race mein bani row kuchli nahi jati.
                # select=id,updated_at: representation mein poori
                # multi-MB row wapas nahi aayegi (Run #94 jad), par
                # zero-row conflict pehchan barkarar rahegi.
                status, text = self._call_opener(
                    "POST",
                    f"{self.url}/rest/v1/app_state"
                    "?select=id,updated_at",
                    self._headers(
                        {"Prefer": "resolution=ignore-duplicates,"
                                   "return=representation"}), body)
                ok_statuses = (200, 201)
            else:
                # Sachcha CAS: ek atomic UPDATE ... WHERE id AND
                # updated_at = padha hua token.
                qid = urllib.parse.quote(str(self.state_id), safe="")
                qts = urllib.parse.quote(
                    str(self._fetched_updated_at), safe="")
                status, text = self._call_opener(
                    "PATCH",
                    f"{self.url}/rest/v1/app_state"
                    f"?id=eq.{qid}&updated_at=eq.{qts}"
                    "&select=id,updated_at",
                    self._headers({"Prefer": "return=representation"}),
                    body)
                ok_statuses = (200,)
            if status not in ok_statuses:
                if (_is_statement_timeout(status, text)
                        and timeout_retries
                        < _STATEMENT_TIMEOUT_MAX_RETRIES):
                    timeout_retries += 1
                    # Har timeout retry par aur sakht prune: pehle
                    # 2 MiB, phir 1.33 MiB, phir 1 MiB budget.
                    # Protected approval-ready/queued row prune
                    # kabhi nahi hatata, isliye Approval ka data
                    # retry mein khoye nahi.
                    self.last_prune = prune_state(
                        state,
                        max_bytes=max(
                            1024 * 1024,
                            _STATE_PRUNE_BUDGET_BYTES
                            // (timeout_retries + 1)))
                    notes.append(
                        f"statement timeout retry {timeout_retries}"
                        f"/{_STATEMENT_TIMEOUT_MAX_RETRIES} "
                        f"(body {len(body)} bytes)")
                    _sleep(_STATEMENT_TIMEOUT_BACKOFF_SEC[
                        min(timeout_retries - 1,
                            len(_STATEMENT_TIMEOUT_BACKOFF_SEC) - 1)])
                    continue
                raise RuntimeError(redact(
                    f"app_state likhna fail HTTP {status} "
                    f"(body {len(body)} bytes, "
                    f"timeout_retries {timeout_retries}): "
                    f"{text[:200]}", self.env))
            rows = self._parse_rows(text)
            if rows:
                row = rows[0] if isinstance(rows[0], dict) else {}
                data = row.get("data")
                self._fetched_data = (
                    copy.deepcopy(data) if isinstance(data, dict)
                    else copy.deepcopy(state))
                self._fetched_updated_at = row.get("updated_at") or token
                self._row_exists = True
                return {"ok": True, "status": status,
                        "cas_retries": retries,
                        "timeout_retries": timeout_retries,
                        "body_bytes": len(body),
                        "rebase_notes": notes}
            # Zero row = conflict (doosra writer / race insert).
            retries += 1
            if retries > _CAS_MAX_RETRIES:
                raise SupabaseConflictError(redact(
                    f"app_state conflict: {_CAS_MAX_RETRIES} rebase "
                    "retry ke baad bhi row badalti rahi, likhai roki "
                    "(andha overwrite nahi)", self.env))
            fresh_data, fresh_token, exists = self._refetch_pinned()
            if not exists:
                raise SupabaseConflictError(redact(
                    "app_state conflict: pinned row gayab ho gayi, "
                    "chup-chaap dobara nahi banayi", self.env))
            merged = _rebase_state(
                self._fetched_data, state, fresh_data, notes)
            state.clear()
            state.update(merged)
            self._fetched_data = copy.deepcopy(fresh_data)
            self._fetched_updated_at = fresh_token
            self._row_exists = True

    def upsert_generation_job(self, job):
        """generation_jobs ledger mein ek row (schema.sql wali table).
        Table abhi na bani ho toh error wapas — poora sync nahi rukta."""
        if not isinstance(job, dict):
            return {"ok": False, "error": "job must be a dict"}
        # validate string fields
        job_id = _safe_json_string(job.get("id") or "")
        channel = _safe_json_string(job.get("channel") or "snap")
        kind = _safe_json_string(job.get("kind") or "reel")
        gen_status = _safe_json_string(job.get("generation_status") or "blocked")
        media_url = _safe_json_string(job.get("media_url") or "", 2000)
        gen_error = _safe_json_string(
            job.get("error") or job.get("generation_error") or "", 2000)
        payload = {}
        for k in ("container", "artifact", "media_note"):
            v = job.get(k)
            if v is not None:
                payload[k] = _safe_json_string(v, 2000) if not isinstance(v, dict) else v
        body = json.dumps({
            "id": job_id,
            "channel": channel,
            "kind": kind,
            "generation_status": gen_status,
            "media_url": media_url,
            "generation_error": gen_error,
            "payload": payload,
            "updated_at": _now_iso()}).encode()
        status, text = self._call_opener(
            "POST", f"{self.url}/rest/v1/generation_jobs",
            self._headers({"Prefer": "resolution=merge-duplicates,"
                                     "return=minimal"}), body)
        if status not in (200, 201, 204):
            return {"ok": False, "error": redact(
                f"generation_jobs ledger fail HTTP {status} "
                f"(schema.sql chalaya?): {text[:160]}", self.env)}
        return {"ok": True, "status": status}

    def delete_media(self, bucket, object_path):
        """Bucket se ek object asal mein delete karo (storage cleanup).
        Sirf generation/ ya test/ prefix chalega — galti se koi aur
        file kabhi nahi udegi."""
        bucket = bucket or (self.env.get("SUPABASE_MEDIA_BUCKET")
                            or "media-temp")
        if not (_safe_path_component(bucket) and "/" not in bucket) \
                or not _safe_path_component(object_path):
            return {"ok": False, "error": "invalid bucket/object_path"}
        if not (object_path.startswith("generation/")
                or object_path.startswith("test/")):
            return {"ok": False,
                    "error": "sirf generation/ ya test/ prefix delete hoga"}
        url = (f"{self.url}/storage/v1/object/"
               f"{urllib.parse.quote(bucket)}/"
               f"{urllib.parse.quote(object_path, safe='')}")
        # 22 Dec 2026 jad: _headers() Content-Type application/json
        # lagata hai aur body khaali hai — Supabase storage har
        # delete HTTP 400 "Body cannot be empty when content-type
        # is set to 'application/json'" se rok deta tha. Isiliye
        # storage cleanup/purge kabhi asal delete kar hi nahi paya.
        headers = {"apikey": self._key,
                   "Authorization": f"Bearer {self._key}"}
        status, text = self._call_opener(
            "DELETE", url, headers, b"")
        if status not in (200, 204, 404):
            return {"ok": False, "error": redact(
                f"storage delete fail HTTP {status}: {text[:160]}",
                self.env)}
        return {"ok": True, "status": status, "bucket": bucket,
                "object_path": object_path}

    def renew_signed_url(self, bucket, object_path, expires_in=604800):
        """Bucket/path se naya signed URL (renewal) — upload nahi."""
        if not (_safe_path_component(bucket) and "/" not in bucket) or not _safe_path_component(object_path):
            return {"error": "invalid bucket/object_path"}
        if not (1 <= int(expires_in) <= 7 * 24 * 3600):
            return {"error": "expires_in out of range (1s..7d)"}
        from media_host import supabase_signed_url
        env2 = dict(self.env)
        if not (env2.get("SUPABASE_SERVICE_KEY") or "").strip():
            env2["SUPABASE_SERVICE_KEY"] = self._key
        env2["SUPABASE_URL"] = self.url
        env2["SUPABASE_MEDIA_BUCKET"] = bucket or "media-temp"
        result = supabase_signed_url(object_path, expires_in=expires_in,
                                     env=env2)
        if not isinstance(result, dict) or not result.get("url"):
            return {"error": "signed URL failed to generate"}
        # validate returned URL
        url = result["url"]
        if not isinstance(url, str) or not url.startswith("https://") or \
                not _validate_url_host(url, env2):
            return {"error": "signed URL unsafe or empty"}
        return {"url": url}

    def upload_media(self, local_path, object_path, bucket=None):
        """Generated file Supabase Storage (private bucket) mein daalo,
        signed URL wapas. Bucket na ho / fail ho toh {'error': wajah} —
        jhootha media_url kabhi nahi banta."""
        bucket = bucket or (self.env.get("SUPABASE_MEDIA_BUCKET")
                            or "media-temp")
        if not (_safe_path_component(bucket) and "/" not in bucket) or not _safe_path_component(object_path):
            return {"error": "invalid bucket/object_path"}
        if not isinstance(local_path, str) or not os.path.isfile(local_path):
            return {"error": "local file does not exist"}
        if os.path.islink(local_path):
            return {"error": "symlink upload not allowed"}
        try:
            size = os.path.getsize(local_path)
        except OSError:
            return {"error": "cannot stat local file"}
        _bucket_max = _MAX_FILE_BYTES
        try:
            _env_max = int(str(self.env.get(
                "SUPABASE_MEDIA_MAX_BYTES") or "").strip())
            if _env_max > 0:
                _bucket_max = _env_max
        except (TypeError, ValueError):
            _bucket_max = 50 * 1024 * 1024
        else:
            if not str(self.env.get(
                    "SUPABASE_MEDIA_MAX_BYTES") or "").strip():
                # Supabase free bucket per-file limit 50MB hai;
                # isse badi file upload HTTP par atkti thi aur
                # wajah generic aati thi (run #53 song long).
                _bucket_max = 50 * 1024 * 1024
        if size > _bucket_max:
            return {"error": (
                f"file {size / 1048576:.1f}MB bucket limit "
                f"{_bucket_max / 1048576:.0f}MB se badi hai -- "
                "encode bitrate cap jaancho, upload nahi hoga")}
        if size > _MAX_FILE_BYTES:
            return {"error": "file too large"}
        with open(local_path, "rb") as f:
            data = f.read()
        ext = os.path.splitext(local_path)[1].lower()
        ctype = {".mp4": "video/mp4", ".mov": "video/quicktime",
                 ".mp3": "audio/mpeg", ".wav": "audio/wav",
                 ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                 ".png": "image/png"}.get(ext, "application/octet-stream")
        url = (f"{self.url}/storage/v1/object/{urllib.parse.quote(bucket)}/"
               f"{urllib.parse.quote(object_path, safe='')}")
        status, text = self._call_opener(
            "POST", url,
            self._headers({"Content-Type": ctype, "x-upsert": "true",
                           "cache-control": "max-age=604800"}),
            data)
        if status not in (200, 201) and (
                "bucket" in text.lower() or status == 404):
            # Bucket schema.sql se banta tha; woh na chala ho toh
            # service_role khud private bucket bana kar ek baar retry
            # kare — warna har media_url yahin ruk jata tha (14 Dec).
            bstatus, _btext = self._call_opener(
                "POST", f"{self.url}/storage/v1/bucket",
                self._headers({"Content-Type": "application/json"}),
                json.dumps({"id": bucket, "name": bucket,
                            "public": False}).encode())
            if bstatus in (200, 201, 409):
                status, text = self._call_opener(
                    "POST", url,
                    self._headers({"Content-Type": ctype,
                                   "x-upsert": "true",
                                   "cache-control": "max-age=604800"}), data)
        if status not in (200, 201):
            return {"error": redact(
                f"storage upload fail HTTP {status} (bucket '{bucket}' "
                f"hai? schema.sql chalao): {text[:160]}", self.env)}
        # Remote read-back (Claude/ChatGPT output-proof, 15 Dec): upload
        # 200 milna saboot nahi — bucket list se wahi object + size
        # milao. Na mile/size alag = fail-closed error, signed URL nahi
        # banega aur job rendered/retry rahega, READY nahi.
        _prefix, _, _name = object_path.rpartition("/")
        _remote_size, _lstatus = None, 0
        _readback_attempts = 0
        # Object-list visibility can lag a successful free-tier upload.
        # Do not re-upload bytes: only retry the proof read, bounded.
        for _readback_attempts in range(1, 4):
            _lstatus, _ltext = self._call_opener(
                "POST", f"{self.url}/storage/v1/object/list/"
                f"{urllib.parse.quote(bucket)}",
                self._headers({"Content-Type": "application/json"}),
                json.dumps({"prefix": _prefix, "search": _name,
                            "limit": 100}).encode())
            _remote_size = None
            if _lstatus in (200, 201):
                try:
                    _rows = json.loads(_ltext or "[]")
                except Exception:
                    _rows = []
                if isinstance(_rows, list):
                    for _row in _rows:
                        if isinstance(_row, dict) and _row.get("name") == _name:
                            _meta = _row.get("metadata") or {}
                            if isinstance(_meta, dict):
                                _remote_size = _meta.get("size")
                            break
            if _remote_size == size:
                break
            if _readback_attempts < 3:
                time.sleep(_readback_attempts)
        if _remote_size != size:
            return {"error": redact(
                f"remote read-back fail: bucket mein object/size nahi "
                f"mila (local {size} bytes, remote {_remote_size!r}, "
                f"list HTTP {_lstatus}) — READY band, retry hoga",
                self.env), "bucket": bucket, "object_path": object_path,
                "remote_verified": False, "remote_size": _remote_size,
                "readback_attempts": _readback_attempts}
        import hashlib as _hl
        _sha = "sha256-" + _hl.sha256(data).hexdigest()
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
            # Asal upload wala bucket hi signed path mein mile — custom
            # bucket par env ka purana bucket mismatch na kare (15 Dec).
            env2["SUPABASE_MEDIA_BUCKET"] = bucket
            sign_error = "bad response"
            returned_url = None
            for _sign_attempt in range(1, 4):
                try:
                    signed = supabase_signed_url(
                        object_path, expires_in=604800, env=env2)
                except Exception as exc:  # noqa: BLE001 — bounded retry below
                    sign_error = redact(
                        f"signed URL request failed: {type(exc).__name__}: "
                        f"{exc}", self.env)
                    if _sign_attempt < 3:
                        time.sleep(_sign_attempt)
                    continue
                returned_url = signed.get("url") if isinstance(signed, dict) else None
                if isinstance(returned_url, str):
                    try:
                        parsed = urllib.parse.urlsplit(returned_url)
                        base = urllib.parse.urlsplit(self.url)
                        signed_path = urllib.parse.unquote(parsed.path)
                        expected_path = (
                            f"/storage/v1/object/sign/{bucket}/{object_path}")
                        token_values = urllib.parse.parse_qs(
                            parsed.query).get("token")
                        if (_validate_url_host(returned_url, env2)
                                and parsed.scheme == "https"
                                and parsed.hostname == base.hostname
                                and parsed.port == base.port
                                and not parsed.fragment
                                and signed_path == expected_path
                                and token_values and token_values[0]):
                            break
                        returned_url = None
                        sign_error = "returned URL path differs from uploaded object"
                    except (TypeError, ValueError):
                        returned_url = None
                        sign_error = "signed URL malformed"
                elif isinstance(signed, dict):
                    sign_error = str(signed.get("error") or "signed URL missing")
                if _sign_attempt < 3:
                    time.sleep(_sign_attempt)
            if not returned_url:
                return {"error": redact(
                    f"signed URL fail after 3 attempts: {sign_error}",
                    self.env), "bucket": bucket, "object_path": object_path,
                    "signed_url_attempts": 3}
            _signed_sha = _sha[7:]
            _byte_error = "remote byte read-back did not match"
            _byte_attempts = 0
            for _byte_attempts in range(1, 4):
                _remote_bytes, _remote_sha, _byte_error = (
                    self._signed_object_digest(returned_url, size))
                if (_remote_bytes == size and _remote_sha == _signed_sha):
                    return {"url": returned_url, "bucket": bucket,
                            "object_path": object_path,
                            "remote_verified": True,
                            "remote_size": _remote_size,
                            "readback_attempts": _readback_attempts,
                            "byte_readback_attempts": _byte_attempts,
                            "signed_url_attempts": _sign_attempt,
                            "sha256": _sha, "remote_sha256": _remote_sha,
                            "bytes": size,
                            "note": "remote size aur exact byte SHA-256 "
                                    "read-back verify hua"}
                if (_remote_bytes == size and _remote_sha
                        and _remote_sha != _signed_sha):
                    _byte_error = "remote SHA-256 mismatch"
                if _byte_attempts < 3:
                    time.sleep(_byte_attempts)
            return {"error": redact(
                f"remote byte read-back fail after 3 attempts: "
                f"{_byte_error}", self.env),
                "bucket": bucket, "object_path": object_path,
                "remote_verified": False, "remote_size": _remote_bytes,
                "readback_attempts": _readback_attempts,
                "byte_readback_attempts": _byte_attempts,
                "signed_url_attempts": _sign_attempt}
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
    rule = _CHANNEL_FORMAT_RULES.get(channel) or {} \
        if isinstance(channel, str) else {}
    terms = {_norm_format_text(b) for b in rule.get("banned") or []}
    if isinstance(channel, str):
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
    if not _known_channel(channel) or not isinstance(prompt, dict):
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



# History growth cap (Batch26 lane E, 15 Dec 2026). Cap pehle se tha
# (500 hash / 60 hook per channel, nightly_pack HISTORY_CAP /
# HOOK_HISTORY_CAP ke barabar) — draft ka "cap hai hi nahi" galat tha.
# Asal kamzori teen thi: (1) dedupe pehli occurrence rakhta tha, toh
# haal mein dohraaya hash purani jagah atka reh kar cap mein gir
# sakta tha aur novelty kamzor padti; (2) entry ki lambai par koi
# seema nahi thi — ek vishaal string poori history phula deti;
# (3) hook history mein ajnabi channel key bhi barkarar rehti thi.
# 90-din time rotation yahan NAHI hai: hash ke saath timestamp rakha
# hi nahi jata, toh umar se saaf karna invented hoga. Count cap hi
# asal seema hai — 500 hash, roz 3 prompt par ~166 raat, 90-din
# anti-repeat window se kahin aage, isliye cap novelty nahi kaat-ta.
HISTORY_CAP = 500
HOOK_HISTORY_CAP = 60
_HISTORY_ENTRY_MAX = 128   # nightly_pack _valid_hash ki seema
_HOOK_ENTRY_MAX = 200      # dynamic_prompt_engine hook_id seema


def _history_entry_ok(value, max_len):
    """Asal hash/hook_id chhota bina-space slug hota hai; usse alag
    entry kabhi kisi asal hash se match nahi hogi, sirf jagah legi."""
    return (isinstance(value, str) and 1 <= len(value) <= max_len
            and all(ord(c) > 32 and ord(c) != 127 for c in value))


def _cap_history(items, cap, max_len):
    """Aakhri `cap` unique entry, haal wali occurrence ki jagah par.

    Ulta chal kar pehli baar dikhi (yani sabse haal ki) occurrence
    rakhi jati hai — dohraaya gaya purana hash aakhir mein aa jata
    hai aur cap use nahi girata. Novelty suraksha haal ke hash par
    hai, isliye yahi kram sahi hai."""
    if not isinstance(items, (list, tuple)):
        return []
    seen, out_rev = set(), []
    for value in reversed(items):
        if _history_entry_ok(value, max_len) and value not in seen:
            seen.add(value)
            out_rev.append(value)
            if len(out_rev) >= cap:
                break
    out_rev.reverse()
    return out_rev


def extract_histories(state):
    """State se prompt-hash + hook history nikalo (dedupe/rotation ka
    asal bhandar). Jagah kram se: top-level nightlyPromptHistory /
    nightlyHookHistory, warna nightlyPrompts ke andar rakhi copy
    (app ka migrate() top-level naye field uda deta hai, par
    nightlyPrompts ke object jaise-ke-taise rakhta hai — isliye merge
    history prompt ke andar bhi rakhta hai), warna prompts ke apne
    hash/hook_id. Kuch na ho toh khaali — nakli history nahi.
    Lauti history hamesha cap ke andar hai (HISTORY_CAP hash,
    HOOK_HISTORY_CAP hook per asal channel), haal ke hash barkarar."""
    st = state if isinstance(state, dict) else {}
    hashes = _cap_history(st.get("nightlyPromptHistory"),
                          HISTORY_CAP, _HISTORY_ENTRY_MAX)
    hooks = {}
    raw_hooks = st.get("nightlyHookHistory")
    if isinstance(raw_hooks, dict):
        hooks = {ch: _cap_history(v, HOOK_HISTORY_CAP, _HOOK_ENTRY_MAX)
                 for ch, v in raw_hooks.items()
                 if ch in CHANNEL_NAMES and isinstance(v, list)}
    prompts = [p for p in st.get("nightlyPrompts") or []
               if isinstance(p, dict)]
    if not hashes:
        for p in prompts:
            carried = _cap_history(p.get("prompt_history"),
                                   HISTORY_CAP, _HISTORY_ENTRY_MAX)
            # Barabar lambai par baad wala prompt jeete — wohi haal
            # ki copy hai; chhoti (kharab) copy purani ko nahi kaategi.
            if carried and len(carried) >= len(hashes):
                hashes = carried
    if not any(hooks.values()):
        for p in prompts:
            carried = p.get("hook_history")
            if isinstance(carried, dict) and any(
                    ch in CHANNEL_NAMES and isinstance(v, list) and v
                    for ch, v in carried.items()):
                # Break nahi: aakhri prompt ki copy sabse haal ki hai.
                hooks = {ch: _cap_history(v, HOOK_HISTORY_CAP,
                                          _HOOK_ENTRY_MAX)
                         for ch, v in carried.items()
                         if ch in CHANNEL_NAMES and isinstance(v, list)}
    for p in prompts:      # aakhri raat ke prompt bhi history mein pakke
        # Bina shart jodo: hash pehle se ho tab bhi uski haal ki
        # occurrence aakhir mein aayegi (keep-last dedupe), warna
        # woh purani jagah se cap mein gir kar repeat khol deta.
        if p.get("hash"):
            hashes.append(p["hash"])
        ch, hid = p.get("channel"), p.get("hook_id")
        if ch in CHANNEL_NAMES and hid:
            hooks.setdefault(ch, []).append(hid)
    return (_cap_history(hashes, HISTORY_CAP, _HISTORY_ENTRY_MAX),
            {ch: _cap_history(h, HOOK_HISTORY_CAP, _HOOK_ENTRY_MAX)
             for ch, h in hooks.items() if ch in CHANNEL_NAMES})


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
        wajah = format_violation(ch, pr) if _known_channel(ch) else ""
        if wajah:
            format_blocked.append({
                "channel": ch,
                "title": _safe_json_string(pr.get("topic") or pr.get("title")
                             or "Nightly idea", 500),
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
    pack_hist = pack.get("promptHistory")
    hashes = [h for h in pack_hist if isinstance(h, str) and h] \
        if isinstance(pack_hist, list) else list(old_hashes)
    for pr in prompts:
        # Cycle126: malformed hash (list) history mein jaakar
        # dict.fromkeys par crash karta tha; sirf asal string.
        if isinstance(pr.get("hash"), str) and pr["hash"] \
                and not pr.get("repeat_90d") \
                and pr["hash"] not in hashes:
            hashes.append(pr["hash"])
    hashes = list(dict.fromkeys(hashes))[-500:]
    pack_hooks = pack.get("hookHistory")
    if isinstance(pack_hooks, dict) and pack_hooks:
        hooks = {ch: [h for h in v or [] if isinstance(h, str) and h]
                 for ch, v in pack_hooks.items() if isinstance(v, list)}
    else:
        hooks = {ch: list(v) for ch, v in old_hooks.items()}
    for pr in prompts:
        ch, hid = pr.get("channel"), pr.get("hook_id")
        if _known_channel(ch) and isinstance(hid, str) and hid \
                and not pr.get("repeat_90d"):
            lst = hooks.setdefault(ch, [])
            if not lst or lst[-1] != hid:
                lst.append(hid)
    hooks = {ch: h[-60:] for ch, h in hooks.items()}
    # Run #94 jad: har prompt ke andar 270-hash history + hook
    # history ki poori copy state phulati thi. extract_histories
    # aakhri prompt ki copy hi sabse haal ki maanta hai, isliye
    # copy sirf aakhri prompt par — baaki par purani copy bhi saaf.
    for _idx, pr in enumerate(prompts):
        if _idx == len(prompts) - 1:
            pr["prompt_history"] = hashes[-270:]
            pr["hook_history"] = hooks
        else:
            pr.pop("prompt_history", None)
            pr.pop("hook_history", None)
    st["nightlyPromptHistory"] = hashes
    st["nightlyHookHistory"] = hooks
    st["nightlyPrompts"] = prompts
    st["nightlyReplyDrafts"] = drafts
    # 26 Dec quality learning pack se state mein (agar pack laaya hai).
    _pack_ql = pack.get("qualityLearning")
    if isinstance(_pack_ql, dict) and _pack_ql.get("present") is True:
        st["qualityLearning"] = copy.deepcopy(_pack_ql)
        _ql_dirs = _pack_ql.get("directives")
        if isinstance(_ql_dirs, dict):
            st["qualityDirectives"] = {
                str(ch): [str(x)[:220] for x in (v or [])[:5]
                         if isinstance(x, str) and x.strip()]
                for ch, v in _ql_dirs.items() if isinstance(v, list)}
    # Chotu queue sync (15 Dec): pack ke aiAnswers state.aiQueue mein
    # answered bankar wapas — app sync par wahi padhega, haath se pack
    # import zaroori nahi. Jawab na aaye toh pending barkarar.
    _answers = [a for a in pack.get("aiAnswers") or []
                if isinstance(a, dict) and a.get("answer")]
    if _answers:
        _queue = [dict(q) for q in st.get("aiQueue") or []
                  if isinstance(q, dict)]
        for _a in _answers:
            for _q in _queue:
                if (_a.get("id") and _a.get("id") == _q.get("id")) or \
                        (_a.get("question") and _a.get("question")
                         == _q.get("question")):
                    _q["status"] = "answered"
                    _q["answer"] = _safe_json_string(_a["answer"], 4000)
                    _q["provider"] = _safe_json_string(
                        _a.get("provider") or "nightly AI", 100)
        st["aiQueue"] = _queue
    if pack.get("aiAnswersStatus"):
        st["aiAnswersStatus"] = _safe_json_string(
            pack["aiAnswersStatus"], 50)

    usage = st.get("usage") if isinstance(st.get("usage"), dict) else {}
    pack_usage = pack.get("usage")
    if isinstance(pack_usage, dict):
        for name, u in pack_usage.items():
            if not isinstance(u, dict):
                continue
            cur = usage.get(name) if isinstance(usage.get(name), dict) else {}
            def _calls(v):
                # Cycle127: bool calls 0 ( _merge_usage jaisa hi);
                # True pehle 1 gin liya jata tha.
                if isinstance(v, bool):
                    return 0
                try:
                    return int(v or 0)
                except (ValueError, TypeError, OverflowError):
                    return 0
            calls = max(0, _calls(cur.get("calls")) + _calls(u.get("calls")))
            cur = {"calls": calls,
                   "last": _usage_last(cur.get("last"), u.get("last"))}
            usage[name] = cur
    st["usage"] = usage

    posts = st.get("posts") if isinstance(st.get("posts"), list) else []
    # Cycle126: post title/id + prompt text str() laundering band —
    # existing title=["Hook | SnapBakchod"] literal bankar asal post
    # ko rok/rename karta tha, id=123/True "123"/"True" banta tha;
    # hook_line=["viral"] dikhne wala title "['viral'] | ..." ban
    # jata tha, script/caption/media bhi waisa hi. Pehchan aur
    # dikhne wala text sirf asal string se; malformed fallback par
    # agla asal string field, warna default.
    def _str_field(obj, names, cap, default=""):
        for _n in names:
            _v = obj.get(_n)
            if isinstance(_v, str) and _v.strip():
                return _safe_json_string(_v, cap)
        return default
    titles = {p["title"] for p in posts
              if isinstance(p, dict)
              and isinstance(p.get("title"), str) and p["title"]}
    post_ids = {p["id"] for p in posts
                if isinstance(p, dict)
                and isinstance(p.get("id"), str) and p["id"]}
    today = _now_iso(now)[:10]
    added = 0
    for pr in prompts:
        ch = pr.get("channel")
        if not _known_channel(ch):
            continue
        # Title hook line se (har raat naya), dedupe prompt hash se.
        # Pehle title topic|channel pakka tha — pehli raat ke baad
        # IDEA post kabhi judta hi nahi tha, chahe prompt naya ho.
        # Hook/hash na ho (purana pack) toh purana title-dedupe hi.
        headline = _str_field(
            pr, ("hook_line", "title", "topic"), 300, "Nightly idea")
        title = f"{headline} | {CHANNEL_NAMES[ch]}"
        pr_hash = pr.get("hash") if isinstance(pr.get("hash"), str) \
            and pr["hash"] else ""
        post_id = _nightly_post_id(ch, pr_hash if pr_hash else title)
        if post_id in post_ids:
            continue
        if not pr_hash and title in titles:
            continue
        if title in titles:      # wahi hook line phir aayi (naya cycle)
            title = f"{headline} ({today}) | {CHANNEL_NAMES[ch]}"
        titles.add(title)
        post_ids.add(post_id)
        note = _str_field(pr, ("analytics_note",), 500)
        hook_id = _str_field(pr, ("hook_id",), 100)
        if hook_id:
            note = (f"Hook: {hook_id}"
                    + (f" — {note}" if note else ""))
        script_val = _str_field(pr, ("script", "prompt"), 50000)
        desc_val = _str_field(pr, ("description",), 5000)
        cap_val = _str_field(pr, ("caption",), 2000)
        src_val = _str_field(pr, ("source",), 100, "local")
        posts.append({
            "id": post_id, "channel": ch,
            "platform": "", "title": title,
            "script": script_val,
            "description": desc_val,
            "caption": cap_val,
            "source": f"Nightly cron ({src_val})",
            "musicSource": "Pixabay / library", "rights": "green",
            "status": "IDEA", "scheduleDate": "", "scheduleTime": "",
            "views": 0, "likes": 0, "comments": 0, "shares": 0,
            "saves": 0, "retention": 0, "flops": 0,
            "analysisNote": note,
            "media_url": _str_field(pr, ("media_url",), 2000),
            "thumbnail_url": _str_field(pr, ("thumbnail_url",), 2000),
            "created": today, "format": "short"})
        added += 1
    st["posts"] = posts

    trends = st.get("trends") if isinstance(st.get("trends"), list) else []
    # Cycle125: trend topic str() laundering band — pack topic
    # ["viral"] literal "['viral']", 123 "123", True "True" bankar
    # store ho jata tha; malformed existing topic asal string topic
    # ko rok deta tha. Pehchan sirf asal string se.
    seen_topics = {t["topic"].strip().lower() for t in trends
                   if isinstance(t, dict)
                   and isinstance(t.get("topic"), str)}
    trends_added = 0
    pack_trends = pack.get("trends")
    if isinstance(pack_trends, list):
        for t in pack_trends:
            if not isinstance(t, dict) or t.get("error"):
                continue
            if not isinstance(t.get("topic"), str):
                continue
            topic = t["topic"].strip()
            if not topic or topic.lower() in seen_topics:
                continue
            if len(topic) > 500:
                topic = topic[:500]
            seen_topics.add(topic.lower())
            ch = t.get("channel") if _known_channel(t.get("channel")) else "snap"
            trends.append({
                "id": _nightly_post_id(ch, "trend|" + topic), "channel": ch,
                "topic": topic, "source": _safe_json_string(t.get("source") or "nightly", 100),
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
            pass  # C49:OPTIONAL-IMPORT
    # nightlyReplyDrafts asal Reply queue mein (dedupe id/dedup_key/ledger)
    replies = st.get("replies") if isinstance(st.get("replies"), list) else []
    # Cycle124: reply dedupe str() laundering band — dedup_key=["k1"]
    # asal "['k1']" draft ko, ledger 123 asal "123" ko, True "True" ko
    # rok deta tha; malformed draft id/dedup_key/channel raw store ho
    # jata tha. Pehchan sirf non-empty string; bina string pehchan
    # wala draft skip (dedupe pakka nahi, repeat ka khatra).
    def _id_str(v):
        return v if isinstance(v, str) and v else ""
    seen_r = {k for r in replies if isinstance(r, dict)
              for k in [_id_str(r.get("dedup_key")) or _id_str(r.get("id"))]
              if k}
    sent_keys = {_id_str(x.get("dedup_key"))
                 for x in st.get("replyLedger") or []
                 if isinstance(x, dict) and x.get("status") in ("sent", "attempting")}
    sent_keys.discard("")
    for d in drafts:
        if not isinstance(d, dict):
            continue
        key = _id_str(d.get("dedup_key")) or _id_str(d.get("id"))
        if not key or key in seen_r or key in sent_keys:
            continue
        seen_r.add(key)
        replies.append({"id": _id_str(d.get("id")),
                        "comment_id": _id_str(d.get("comment_id")) or _id_str(d.get("id")),
                        "channel": d.get("channel") if isinstance(d.get("channel"), str)
                        and d.get("channel") in CHANNEL_NAMES else "",
                        "platform": d.get("platform", "instagram"),
                        "author": _safe_json_string(d.get("author", ""), 500),
                        "text": _safe_json_string(d.get("text", ""), 2000),
                        "draft": _safe_json_string(d.get("draft") or "", 5000),
                        "kind": _safe_json_string(d.get("kind", ""), 100),
                        "action": _safe_json_string(d.get("action", ""), 100),
                        "needs_approval": True,
                        "dedup_key": key, "status": "PENDING",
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

def _job_id(v):
    # Cycle128: job/post id unhashable crash band — id=["a"]/{"x":1}
    # par normalize/find_queued/apply TypeError dete the, bina-id
    # dusra job None-dedupe se gayab, 1/True takra kar dab jata tha.
    # Cycle123 niyam: asal id sirf non-empty string; malformed =
    # no-id item — state mein bacha rahe, na dedupe na merge.
    return v if isinstance(v, str) and v else ""


def normalize_report(state):
    """A27: bina-id / non-dict ginati summary ke liye."""
    out = {"bina_id": 0, "non_dict": 0}
    if not isinstance(state, dict):
        return out
    for container in ("generation_jobs", "generationQueue", "posts"):
        items = state.get(container)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                out["non_dict"] += 1
            elif not _job_id(item.get("id")):
                out["bina_id"] += 1
    return out


def normalize_generation_jobs(state):
    """Canonical naam generation_jobs (app ka db.generation_jobs wahi).
    Purana generationQueue usi mein mil jata hai, id dedupe ke saath,
    aur alag queue state mein nahi rehti — dono taraf ek hi jagah."""
    if not isinstance(state, dict):
        return state
    jobs, seen = [], {}
    for container in ("generation_jobs", "generationQueue"):
        items = state.get(container)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            iid = _job_id(item.get("id"))
            if iid and iid in seen:
                # A27: pehli (purani) copy nayi ko dabaye nahi —
                # updated/generated samay mein jo nayi, wahi jeete.
                _prev = jobs[seen[iid]]
                _prev_ts = _usage_last(
                    _prev.get("updated_at"), _prev.get("generated_at"),
                    _prev.get("finished_at")) or ""
                _new_ts = _usage_last(
                    item.get("updated_at"), item.get("generated_at"),
                    item.get("finished_at")) or ""
                if _new_ts > _prev_ts:
                    jobs[seen[iid]] = item
                continue
            if iid:
                seen[iid] = len(jobs)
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
    if raw.upper() in ("WAITING_FOR_FREE_QUOTA", "WAITING_FOR_FREE_GPU",
                       "WAITING_FOR_LYRICS", "WAITING_FOR_VOCAL_REVIEW",
                       "WAITING_FOR_LYRIC_ALIGNMENT", "QA_FAILED"):
        return raw.upper()  # wait/QA lifecycle mein saaf dikhega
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


# Batch16 (Mercury stale-running draft): crash requeue ki seema.
# Isse zyada stale-running mile toh blocked — quota crash-loop band.
MAX_STALE_REQUEUE = 3


def _is_corrupt_counter(value):
    """Counter corrupt hai kya: None/missing theek (legacy 0), sirf
    int>=0 (bool nahi) valid; baaki sab (str/float/negative/list)
    corrupt — fail-closed, naye retry kabhi nahi milenge."""
    if value is None:
        return False
    if isinstance(value, bool):
        return True
    if isinstance(value, int):
        return value < 0
    return True


def _safe_counter(value):
    """None=0, valid int>=0 wahi, corrupt = cap sentinel (at-cap)."""
    if value is None:
        return 0
    if isinstance(value, bool):
        return MAX_STALE_REQUEUE
    if isinstance(value, int):
        return value if value >= 0 else MAX_STALE_REQUEUE
    return MAX_STALE_REQUEUE


def _stale_running(item, now=None):
    """Crash/timeout par 'running' atka job hamesha ke liye mara nahi:
    started_at 3 ghante se purana (ya hai hi nahi) toh dobara queued.
    Future started_at 1 ghante se zyada aage bhi stale (clock skew /
    galat likhai par job hamesha running atka na rahe)."""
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
        if (started - current).total_seconds() > 3600:
            return True
        return (current - started).total_seconds() > 3 * 3600
    except ValueError:
        return True


def _handle_stale_running(item, now=None):
    """Stale running item: cap ke andar requeue + counter badhao,
    cap/corrupt par blocked + wajah. Wapas True sirf requeue par.
    Status mirror yahan nahi banta — woh apply_job_result ka kaam hai,
    post par status invent karna band."""
    if not _stale_running(item, now):
        return False
    counter = _safe_counter(item.get("crash_requeue_count"))
    if counter >= MAX_STALE_REQUEUE:
        item["generation_status"] = "blocked"
        item["generation_lifecycle"] = "blocked"
        if _is_corrupt_counter(item.get("crash_requeue_count")):
            item["generation_error"] = (
                "crash_requeue_count corrupt hai ({!r}) — "
                "manual intervention chahiye"
            ).format(item.get("crash_requeue_count"))
        else:
            item["generation_error"] = (
                "bahut baar crash hua — ab block, "
                "manual intervention chahiye")
        return False
    item["crash_requeue_count"] = counter + 1
    item["generation_status"] = "queued"
    item["generation_lifecycle"] = "queued"
    item["generation_error"] = ("pichhla run Running par atka tha "
                                "(crash/timeout) — dobara queue")
    return True


def mark_job_running(state, job_id, now=None):
    """Job shuru hote hi Running state mein likho (nightly ise turant
    upsert karta hai, app sync par Running dikhega — Queued par atka
    jhooth nahi). Jude post par bhi wahi haal."""
    return apply_job_result(state, job_id, {
        "generation_status": "running", "generation_error": "",
        "started_at": _now_iso(now), "_keep_generated_at": True}, now=now)


def _free_provider_ready(job, env=None):
    """Resume se pehle wahi provider credentials pakke karo jo runner lega.

    Song route default/legacy auto = Kaggle-only. HF_TOKEN akela song
    resume nahi kar sakta, warna unavailable Kaggle par job galat queued
    ho jata. Explicit official/fallback route ko uska HF credential chahiye.
    """
    import os
    env = os.environ if env is None else env
    if not isinstance(env, collections.abc.Mapping):
        return False
    kind = str(job.get("generation_kind") or "").strip().lower()
    if kind in ("song", "song_reel", "song_video", "gaana_video"):
        route = str(env.get("ACE_ROUTE") or "kaggle").strip().lower()
        if route in ("", "auto"):
            route = "kaggle"
        if route == "kaggle":
            try:
                import kaggle_api
                return kaggle_api.configured(env)
            except Exception:
                return False
        if route in ("official", "fallback"):
            return bool(env.get("HF_TOKEN") or
                        str(env.get("ACE_ANONYMOUS") or "").lower() == "true")
        return False
    # A45: photo-dependent job ke liye photo key hi chahiye —
    # sirf text key (Groq/Gemini) photo nahi bana sakti. Agnes
    # health fail ghoshit ho toh key hona zinda hona nahi hai.
    _agnes_ok = bool(str(env.get("AGNES_API_KEY") or "").strip()) \
        and str(env.get("AGNES_HEALTH_OK") or "").strip().lower() \
        not in ("false", "0", "no")
    if kind in ("photo_post", "photo-post", "image", "reel", "reels",
                "shayari", "bakchodi", "comedy", "editing",
                "ramtech", "template"):
        return bool(str(env.get("CLOUDFLARE_API_TOKEN")
                        or "").strip()) or _agnes_ok
    return any(env.get(k) for k in ("GROQ_API_KEY", "GEMINI_API_KEY",
               "CLOUDFLARE_API_TOKEN", "NVIDIA_API_KEY", "HF_TOKEN")) \
        or _agnes_ok

def resume_waiting(state, job_id, env=None):
    """WAITING job explicit resume — ek hi baar. Dobara resume
    (already queued/done) duplicate nahi banayega, no-op."""
    # Cycle129: resume bacha hua id-raasta tha — state=None/list par
    # crash, id=["a"] resume hokar queued orphan (find_queued use
    # kabhi uthayega nahi, ok True jhooth), id=1 par job_id=True se
    # galat job resume. Malformed id = resume nahi, kuch nahi chhuo.
    if not isinstance(state, dict) or not _job_id(job_id):
        return {"ok": False, "resumed": False,
                "wajah": "job id asal string nahi — resume band"}
    normalize_generation_jobs(state)
    for job in state.get("generation_jobs") or []:
        if isinstance(job, dict) and _job_id(job.get("id")) == job_id:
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

def auto_resume_waiting(state, env=None, now=None, min_wait_hours=12):
    """WAITING job khud resume (17 Dec gali: kabhi resume hi nahi
    hota tha). Seema: sirf FREE_GPU/QUOTA, kam-se-kam min_wait_hours
    purana (quota reset ka samay), provider chaabi pakki, resume
    ginati <3. Lyrics/vocal/alignment wait owner ka hai, auto nahi."""
    import datetime as _dt
    if not isinstance(state, dict):
        return {"resumed": []}
    if not isinstance(now, _dt.datetime):
        now = _dt.datetime.now(_dt.timezone.utc)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=_dt.timezone.utc)
    else:
        # Mercury audit: reset boundary 00:00 UTC hai; IST caller
        # aaye toh bhi hisaab UTC par hi hoga.
        now = now.astimezone(_dt.timezone.utc)
    normalize_generation_jobs(state)
    resumed = []
    for container in JOB_CONTAINERS:
        for job in state.get(container) or []:
            if not isinstance(job, dict):
                continue
            _gst = str(job.get("generation_status") or "").upper()
            # A46: plain "waiting" park ka unpark — asal wajah
            # song_wait_status mein hai, wahi status maano.
            if _gst == "WAITING" and job.get("song_wait_status"):
                _gst = str(job["song_wait_status"]).upper()
                job["generation_status"] = _gst
            if _gst == "WAITING_FOR_LYRICS":
                if str(job.get("lyrics") or "").strip() or \
                        job.get("lines"):
                    job["generation_status"] = "queued"
                    job["generation_lifecycle"] = "queued"
                    job.pop("song_wait_status", None)
                    resumed.append(_job_id(job.get("id")))
                continue
            if _gst not in (
                    "WAITING_FOR_FREE_GPU", "WAITING_FOR_FREE_QUOTA",
                    "WAITING_FOR_MEDIA_REVIEW"):
                continue
            if _safe_counter(job.get("resume_count")) >= 3:
                # Guarantee2-C: gaana quota-wait cycle reset —
                # resume seema par blocked owner-review hamesha ki
                # bandish thi, quota khulne par bhi gaana nahi
                # uthta tha. Song job naya cycle lega (reset
                # boundary/provider shartein neeche waisi hi);
                # baaki job par purani seema barkarar.
                _kind_rs = str(
                    job.get("generation_kind") or job.get("kind")
                    or job.get("reel_kind") or "").strip().lower()
                if _kind_rs in ("song", "song_reel", "song_master",
                                "song_video", "gaana",
                                "gaana_video") or str(
                        job.get("id") or "").startswith(
                        "snap-song-"):
                    _cyc_rs = job.get("resume_cycles")
                    job["resume_cycles"] = (
                        _cyc_rs + 1 if isinstance(_cyc_rs, int)
                        and not isinstance(_cyc_rs, bool)
                        and _cyc_rs >= 0 else 1)
                    job["resume_count"] = 0
                else:
                    # 4th trial A5: resume seema paar job hamesha
                    # WAITING atka rehta tha, gate use pass+warning
                    # manta tha. Ab blocked + saaf wajah, owner dekhe.
                    job["generation_status"] = "blocked"
                    job["generation_lifecycle"] = "blocked"
                    job["generation_error"] = (
                        "WAITING resume seema (3) paar — wajah quota "
                        "nahi lagti, khud dekh kar faisla karo: "
                        + str(job.get("generation_error") or "")[:400])
                    continue
            raw = str(job.get("waiting_since") or "")
            try:
                since = _dt.datetime.fromisoformat(
                    raw.replace("Z", "+00:00"))
                if since.tzinfo is None:
                    since = since.replace(tzinfo=_dt.timezone.utc)
            except ValueError:
                # A45 stamp recovery: waiting_since na ho toh job
                # hamesha atki rehti thi. Ab stamp lagao — resume
                # agle chakkar mein, turant nahi (samay ka saboot
                # pehle bane, phir intezaar gina jaye).
                job["waiting_since"] = now.isoformat(
                    timespec="seconds")
                continue
            # Run #51 jad: Cloudflare quota roz 00:00 UTC (5:30 AM
            # IST) reset hota hai. Raat 1 baje WAITING hua job
            # 5:30 wale run mein sirf ~4.5 ghante purana hota tha,
            # 12-ghante shart use resume hi nahi karti thi -- reset
            # ke baad bhi package reviewable nahi banta tha. QUOTA
            # wait reset-boundary paar hote hi resume; GPU wait par
            # purani min_wait_hours shart barkarar.
            _status = str(job.get("generation_status") or "").upper()
            _waited = (now - since).total_seconds()
            # 19 Dec: Agnes photo backup zinda ho toh Cloudflare
            # quota wait ka matlab nahi -- job aaj hi resume hogi,
            # photo Agnes se banegi. GPU wait par shart barkarar.
            _env_map = env if isinstance(
                env, collections.abc.Mapping) else os.environ
            _agnes_backup = (
                _status == "WAITING_FOR_FREE_QUOTA"
                and bool(str(_env_map.get("AGNES_API_KEY")
                             or "").strip())
                # A45: Agnes health fail ho toh turant resume nahi.
                and str(_env_map.get("AGNES_HEALTH_OK") or "")
                .strip().lower() not in ("false", "0", "no"))
            if _waited < min_wait_hours * 3600 and not _agnes_backup:
                _reset = now.replace(hour=0, minute=0, second=0,
                                      microsecond=0)
                _quota_reset_passed = (
                    _status == "WAITING_FOR_FREE_QUOTA"
                    and since < _reset <= now)
                if not _quota_reset_passed:
                    continue
            if not _free_provider_ready(job, env):
                continue
            job["resume_count"] = _safe_counter(
                job.get("resume_count")) + 1
            job["generation_status"] = "queued"
            job["generation_lifecycle"] = "queued"
            job.pop("waiting_since", None)
            job["generation_error"] = (
                "WAITING se auto-resume (quota reset samay poora)")
            resumed.append(_job_id(job.get("id")))
    return {"resumed": [r for r in resumed if r]}



# Gehri jaanch 17 Dec: atke job fix ke baad khud dobara chalein.
# Pehle sirf photo_post ke kuch wajah retry hote the — alignment
# fix (49dd96d) ke baad bhi #42 wala blocked gaana aur visual-
# review wale reel atke rehte. Ab blocked + vocal/alignment wait
# + QA fail, retryable wajah par, seema ke andar dobara queue.
# Duplicate/legacy/owner wale kabhi nahi (gate kamzor nahi), din
# mein ek hi baar (ek run mein quota-loop band), kul 2 baar.
_FIX_RESUME_MAX = 2
# Veto shabd-marker se bada hai (17 Dec Copilot finding 1):
# "duplicate photo" marker bankar requeue ho gaya tha aur generic
# "legacy item ..." bhi. Ab duplicate/legacy/manual/corrupt/
# owner/lyrics-nahi/rights-red ka KOI bhi roop veto hai, aur
# structured field (legacy/duplicate_of/owner_review/rights=red/
# error_code) bhi — sirf error text par bharosa nahi.
_FIX_RESUME_VETO = (
    "duplicate", "legacy", "manual", "corrupt", "owner review",
    "owner-review", "owner_review", "waiting_for_lyrics",
    "lyrics nahi", "rights red", "rights_red", "rights: red")
_FIX_RESUME_VETO_FIELDS = (
    "legacy", "legacy_signature", "exact_duplicate", "duplicate",
    "duplicate_of", "owner_review", "manual_intervention")
_FIX_RESUME_MARKERS = (
    "vocal", "lyric", "alignment", "visual review", "quality gate",
    "render fail", "http 404", "http 429", "http 5", "timeout",
    "upload fail", "image fail", "image lane", "contrast",
    "api key", "key nahi", "novelty commit", "provider proof",
    "provenance", "embedded evidence", "photo_post image",
    "preview-blocked", "package gate")


def _fix_resume_vetoed(item, err):
    """Structured veto: field ya error-code ya error text."""
    if any(v in err for v in _FIX_RESUME_VETO):
        return True
    for field in _FIX_RESUME_VETO_FIELDS:
        if item.get(field):
            return True
    if str(item.get("rights") or "").strip().lower() == "red":
        return True
    for field in ("generation_error_code", "block_reason",
                  "blocked_reason"):
        code = str(item.get(field) or "").lower()
        if code and any(v in code for v in _FIX_RESUME_VETO):
            return True
    return False


def _maybe_requeue_blocked(item, now=None):
    """Atka job fix ke baad ek baar phir queue — seema ke saath."""
    status = str(item.get("generation_status") or "")
    if status not in ("blocked", "WAITING_FOR_VOCAL_REVIEW",
                      "WAITING_FOR_LYRIC_ALIGNMENT", "QA_FAILED"):
        return False
    _jid = str(item.get("id") or "")
    # Test-reel sirf proof helper hai — blocked test reel ko har
    # nightly auto-requeue karke Gemini/photo quota jalana band.
    if _jid.startswith("test-reel-"):
        return False
    # Run #68 jad: purana hafta (W51) seed_placeholder False hone ke
    # baad bhi requeue hokar W52 quota/deadline kha raha tha. Week
    # veto ab har item par hai, seed_placeholder par nahi.
    # Hafta IST se banta hai (weekly_queue._iso_week_key), UTC date se
    # nahi: Somvaar 00:00-05:30 IST mein UTC abhi pichhla hafta hota
    # hai, aur current-week job "future" kahlakar requeue veto ho
    # jata tha (28 Dec 2026 00:02 IST prepush fail ki jad).
    try:
        _now_dt = _parse_ts(_now_iso(now))
        _ist = _now_dt.astimezone(
            datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
        _iso = _ist.isocalendar()
        _cur_week = f"{int(_iso[0])}-W{int(_iso[1]):02d}"
    except Exception:
        _cur_week = ""
    # Shared week predicate: purana/aane wala hafta requeue
    # nahi; malformed/anjaan hafta job ko hamesha band nahi karega.
    try:
        import weekly_queue as _wq_requeue
        _rel = _wq_requeue.week_relation(item, _cur_week)
    except Exception:
        _wk = str(item.get("week_key") or "").strip()
        if not _wk:
            _m = re.search(r"(20\d{2}-W\d{2})", _jid)
            _wk = _m.group(1) if _m else ""
        _rel = ("old" if _cur_week and _wk
                and _wk != _cur_week else "unknown")
    if _rel in ("old", "future"):
        return False
    err = str(item.get("generation_error") or "").lower()
    if _fix_resume_vetoed(item, err):
        return False
    if status == "blocked" and not any(
            m in err for m in _FIX_RESUME_MARKERS):
        return False
    kind = str(item.get("generation_kind") or item.get("kind")
               or "").lower()
    if kind in ("photo_post", "photo-post") and _safe_counter(
            item.get("retry_count")) >= MAX_STALE_REQUEUE:
        return False
    if _safe_counter(item.get("fix_resume_count")) >= _FIX_RESUME_MAX:
        return False
    today = _now_iso(now)[:10]
    if str(item.get("fix_resumed_on") or "") == today:
        return False
    # Aaj hi blocked hua gaana usi din dobara queue nahi hoga —
    # gate-block ke turant baad fix-resume wahi mehenga song
    # pipeline usi raat phir ghuma deta tha (quota + wahi fail).
    # Agle din se aam fix-resume niyam chalega.
    _kind_all = str(item.get("generation_kind") or item.get("kind")
                    or item.get("reel_kind") or "").strip().lower()
    if status == "blocked" and _kind_all in (
            "song", "song_reel", "song_master", "song_video",
            "gaana", "gaana_video", "song_long", "song_teaser",
            "long_song"):
        _blocked_dt = _parse_ts(item.get("finished_at")) \
            or _parse_ts(item.get("generated_at"))
        if _blocked_dt is not None and _blocked_dt.astimezone(
                datetime.timezone.utc).date().isoformat() == today:
            return False
    item["fix_resume_count"] = _safe_counter(
        item.get("fix_resume_count")) + 1
    item["fix_resumed_on"] = today
    if kind in ("photo_post", "photo-post"):
        item["retry_count"] = _safe_counter(
            item.get("retry_count")) + 1
    # Original wajah overwrite se pehle history mein bacha lo
    # (17 Dec Copilot finding 1) — jad baad mein bhi dikhe.
    history = item.get("fix_resume_history")
    if not isinstance(history, list):
        history = []
    history.append({
        "on": today, "count": item["fix_resume_count"],
        "original_status": status,
        "original_error": str(item.get("generation_error") or "")})
    item["fix_resume_history"] = history[-5:]
    item["generation_status"] = "queued"
    item["generation_lifecycle"] = "queued"
    item["generation_error"] = (
        "atka job fix ke baad dobara queue "
        f"(fix-resume {item['fix_resume_count']}/{_FIX_RESUME_MAX})")
    return True


def _fill_job_destinations(item):
    """Channel/kind se destination khud bharo; legacy Test reel
    destination khaali/chori ki copy queue mein na atke."""
    if not isinstance(item, dict):
        return
    channel = str(item.get("channel") or "").strip().lower()
    kind = str(item.get("reel_kind") or item.get("generation_kind")
               or item.get("kind") or "").strip().lower()
    if kind in ("photo_post", "photo-post"):
        item["destinations"] = ["instagram"]
        item["platform"] = "instagram"
        return
    if channel not in ("snap", "editing", "ramtech"):
        return
    if kind in ("song", "song_reel", "song_master", "gaana"):
        item["destinations"] = ["youtube", "instagram"]
        item["platform"] = "both"
    else:
        item["destinations"] = ["youtube", "instagram"]
        item["platform"] = "both"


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
    posts = {_job_id(p.get("id")): p for p in state.get("posts") or []
             if isinstance(p, dict) and _job_id(p.get("id"))}
    queued_post_ids, seen_ids, seen_post_ids = set(), set(), set()
    _blank_pid_keys = set()  # A28: post_id khaali queued job ki pehchan
    for job in state["generation_jobs"]:
        _fill_job_destinations(job)
        if job.get("generation_status") == "running":
            _handle_stale_running(job)
        _maybe_requeue_blocked(job)
        if job.get("generation_status") == "rendered":
            # Behaviour badlav (batch16): retry>=3 ya corrupt retry_count
            # par pehle rendered atka rehta / int() crash hota tha,
            # ab blocked + wajah (fail-closed).
            if _safe_counter(job.get("retry_count")) < MAX_STALE_REQUEUE:
                job["generation_status"] = "queued"   # upload retry: dobara render+upload
                job["generation_lifecycle"] = "queued"
            else:
                job["generation_status"] = "blocked"
                job["generation_lifecycle"] = "blocked"
                if _is_corrupt_counter(job.get("retry_count")):
                    job["generation_error"] = (
                        "retry_count corrupt hai ({!r}) — "
                        "manual intervention chahiye"
                    ).format(job.get("retry_count"))
                else:
                    job["generation_error"] = (
                        "bahut baar retry hua — ab block, "
                        "manual intervention chahiye")
        # WAITING_* auto-requeue BAND: quota/GPU pakka khula ho tab
        # explicit resume (status queued) par hi chalega — har nightly
        # uthakar quota jalana band.
        if job.get("generation_status") != "queued":
            continue
        jid = _job_id(job.get("id"))
        if not jid:
            # Bina asal id wala job kaam ke roop mein nahi uthega:
            # result apply_job_result se wapas lag hi nahi sakta,
            # har nightly dobara chal kar quota jalega (Cycle124
            # fail-closed line). Item state mein bacha rehta hai.
            continue
        if jid in seen_ids:
            continue
        pid = _job_id(job.get("post_id"))
        if pid and pid in seen_post_ids:
            continue  # ek post ka dusra queued job = duplicate, band
        seen_ids.add(jid)
        if pid:
            seen_post_ids.add(pid)
        else:
            _t = str(job.get("title") or "").strip().lower()
            if _t:
                _blank_pid_keys.add(
                    (str(job.get("channel") or "").strip().lower(), _t))
        post = posts.get(pid) if pid else None
        if post is not None:
            queued_post_ids.add(_job_id(post.get("id")))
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
        _fill_job_destinations(post)
        if post.get("generation_status") == "running":
            _handle_stale_running(post)
        _maybe_requeue_blocked(post)
        if post.get("generation_status") == "rendered":
            if _safe_counter(post.get("retry_count")) \
                    < MAX_STALE_REQUEUE:
                post["generation_status"] = "queued"
                post["generation_lifecycle"] = "queued"
            else:
                post["generation_status"] = "blocked"
                post["generation_lifecycle"] = "blocked"
                post["generation_error"] = (
                    "bahut baar retry hua — ab block, "
                    "manual intervention chahiye")
        # WAITING_* post bhi auto-requeue nahi hoga (upar wala niyam).
        if post.get("generation_status") != "queued":
            continue
        pid = _job_id(post.get("id"))
        if not pid:
            continue  # bina asal id wala post kaam nahi banega (upar)
        if pid in queued_post_ids or pid in seen_ids:
            continue                    # iska job pehle hi uth chuka hai
        # A28: job ka post_id khaali tha par wahi channel+title ka
        # post queued hai — dono chalenge toh ek kaam do baar.
        _pt = str(post.get("title") or "").strip().lower()
        if _pt and (str(post.get("channel") or "").strip().lower(),
                    _pt) in _blank_pid_keys:
            continue
        seen_ids.add(pid)
        out.append({"container": "posts", "item": post})
    # A28/A47: bina-id + veto-atke ginati summary tak (chup nahi).
    find_queued_jobs.last_report = {
        **normalize_report(state),
        "fix_resume_vetoed": sum(
            1 for coll in ("generation_jobs", "posts")
            for it in (state.get(coll) or [])
            if isinstance(it, dict)
            and str(it.get("generation_status") or "") in (
                "blocked", "WAITING_FOR_VOCAL_REVIEW",
                "WAITING_FOR_LYRIC_ALIGNMENT", "QA_FAILED")
            and _fix_resume_vetoed(
                it, str(it.get("generation_error") or "").lower()))}
    return out


def _photo_route_proof_ok(result):
    """Photo Approval gate: provider, exact source and final bytes must match."""
    if not isinstance(result, dict):
        return False
    route, model = result.get("image_route"), result.get("image_model")
    proof = result.get("image_route_proof")
    # Final jaanch 19 Dec: Agnes backup photo ka proof yahan
    # reject ho raha tha (sirf cloudflare) — CF quota 0 par Agnes
    # se bani photo Approval READY kabhi hoti hi nahi.
    if (route not in ("cloudflare", "agnes", "pixabay")
            or not isinstance(model, str) or not model.strip()
            or not isinstance(proof, dict)):
        return False
    if (proof.get("version") != 1 or proof.get("verified") is not True
            or proof.get("source") != "generated"
            or proof.get("route") != route or proof.get("model") != model):
        return False
    for key in ("source_sha256", "prompt_sha256", "final_sha256",
                "caption_lines_sha256"):
        value = proof.get(key)
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            return False
    media_sha = result.get("media_sha256")
    if not isinstance(media_sha, str):
        return False
    media_hex = media_sha[7:] if media_sha.startswith("sha256-") else media_sha
    if not re.fullmatch(r"[0-9a-f]{64}", media_hex) or media_hex != proof.get("final_sha256"):
        return False
    def positive_int(value):
        return isinstance(value, int) and not isinstance(value, bool) and value > 0
    source_bytes, source_width = proof.get("source_bytes"), proof.get("source_width")
    source_height, final_bytes = proof.get("source_height"), proof.get("final_bytes")
    media_bytes = result.get("media_bytes")
    caption_lines, seed = proof.get("caption_line_count"), proof.get("seed")
    created_at = proof.get("created_at")
    return (positive_int(source_bytes) and positive_int(source_width)
            and source_width >= 512 and positive_int(source_height)
            and source_height >= 512 and positive_int(final_bytes)
            and positive_int(media_bytes) and final_bytes == media_bytes
            and proof.get("final_width") == 1080
            and proof.get("final_height") == 1350
            and isinstance(caption_lines, int) and not isinstance(caption_lines, bool)
            and 0 <= caption_lines <= 4
            and isinstance(seed, int) and not isinstance(seed, bool) and seed >= 0
            and isinstance(created_at, str) and bool(created_at.strip()))


def _photo_caption_lines_ok(result):
    """Return only the exact lyric overlay reported by the renderer.

    The route proof binds the final file and its number of overlay lines,
    so a title or ordinary script cannot be presented as image lyrics.
    """
    if not isinstance(result, dict):
        return None
    lines = result.get("caption_lines")
    proof = result.get("image_route_proof")
    if not isinstance(lines, list) or not isinstance(proof, dict):
        return None
    line_count = proof.get("caption_line_count")
    if (len(lines) > 4
            or isinstance(line_count, bool)
            or not isinstance(line_count, int)
            or line_count != len(lines)):
        return None
    clean = []
    for line in lines:
        if not isinstance(line, str):
            return None
        line = line.strip()
        if not line or len(line) > 500:
            return None
        clean.append(line)
    if proof.get("caption_lines_sha256") != photo_caption_lines_sha256(clean):
        return None
    return clean


def photo_caption_lines_sha256(lines):
    """Canonical hash shared with the Approval UI for the rendered lines."""
    # 18 Dec: saaf photo (koi patti nahi) = 0 lines, sha wahi
    # canonical khaali list ka — proof phir bhi bandha rehta hai.
    if not isinstance(lines, list) or not 0 <= len(lines) <= 4:
        raise ValueError("caption lines must contain 0-4 strings")
    clean = []
    for line in lines:
        if not isinstance(line, str):
            raise ValueError("caption line must be a string")
        line = line.strip()
        if not line or len(line) > 500:
            raise ValueError("caption line is empty or too long")
        clean.append(line)
    payload = json.dumps(clean, ensure_ascii=False, separators=(",", ":"))
    try:
        encoded = payload.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError("caption line is not valid UTF-8 text") from exc
    return hashlib.sha256(encoded).hexdigest()


_STATE_PRUNE_BUDGET_BYTES = 4 * 1024 * 1024


def _serialized_size(value):
    try:
        return len(json.dumps(value, ensure_ascii=False,
                              separators=(",", ":")).encode("utf-8"))
    except Exception:
        return -1


def prune_state(state, max_bytes=_STATE_PRUNE_BUDGET_BYTES, now=None):
    """State ko 5 MiB response cap se neeche rakho (Run #79).

    Sirf tab chalta hai jab serialized size max_bytes se zyada ho.
    Pehle badi history lists trim hoti hain. Phir sabse purane
    finished rows hataye jate hain. Protected rows (approval-ready
    package, queued/running, READY/APPROVED/published) kabhi nahi
    hatte. Returns {pruned, before, after, dropped, over_cap}.
    """
    info = {"pruned": False, "before": 0, "after": 0,
            "dropped": [], "over_cap": False, "trimmed": {}}
    if not isinstance(state, dict):
        return info
    before = _serialized_size(state)
    info["before"] = before
    if before < 0:
        info["after"] = before
        return info

    # Run #94: purane state mein har nightly prompt ke andar
    # prompt_history/hook_history ki duplicate copy ho sakti hai.
    # Budget paar ho toh sirf aakhri prompt ki copy rakho
    # (extract_histories wahi padhta hai), baaki saaf — ginati
    # trimmed mein dikhegi, chup-chaap nahi katega.
    if before > int(max_bytes):
        _prompts = state.get("nightlyPrompts")
        if isinstance(_prompts, list) and len(_prompts) > 1:
            _copies = 0
            for _p in _prompts[:-1]:
                if isinstance(_p, dict) and (
                        "prompt_history" in _p
                        or "hook_history" in _p):
                    _p.pop("prompt_history", None)
                    _p.pop("hook_history", None)
                    _copies += 1
            if _copies:
                info["trimmed"]["nightlyPromptHistoryCopies"] = _copies
                info["pruned"] = True

    # 1) History blobs: sabse purane pehle. A6: har badhne wali
    # key cap ke andar, katauti chup-chaap nahi — trimmed ginati
    # info/summary mein jayegi (novelty yaad kata toh dikhega).
    for _key, _cap in (("mediaFingerprints", 800),
                       ("photoPostSeenHashes", 1000),
                       ("noveltyEvents", 1000),
                       ("noveltyReservations", 500),
                       ("reservations", 500),
                       ("replies", 1000),
                       ("nightlyPrompts", 500),
                       ("trends", 500),
                       ("aiQueue", 500),
                       ("assetRegistry", 1000),
                       ("sceneDiversityLedger", 500),
                       ("usedSeedTopics", 6000),  # A57
                       ("effectCooldownLedger", 1000),
                       ("noveltyLedger", 1000),
                       ("noveltyQuarantine", 200),
                       ("postingLedger", 2000)):
        _val = state.get(_key)
        if isinstance(_val, list) and len(_val) > _cap:
            info["trimmed"][_key] = len(_val) - _cap
            state[_key] = _val[-_cap:]
    if info["trimmed"]:
        info["pruned"] = True
    if before <= int(max_bytes):
        info["after"] = _serialized_size(state)
        return info
    info["pruned"] = True
    # 2) Finished rows: purane pehle, protected kabhi nahi.
    protected = set()
    for coll in ("posts", "generation_jobs"):
        for item in state.get(coll) or []:
            if not isinstance(item, dict):
                continue
            if _approval_ready_package(item) or item.get("preview_only") is True:
                for k in ("id", "post_id"):
                    if item.get(k):
                        protected.add(str(item[k]))
    _drop_candidates = []
    for coll in ("posts", "generation_jobs"):
        items = state.get(coll)
        if not isinstance(items, list):
            continue
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            ids = {str(item.get(k) or "") for k in ("id", "post_id")} - {""}
            if ids & protected:
                continue
            st = str(item.get("generation_status") or "").strip().lower()
            status = str(item.get("status") or "").strip().upper()
            if st in ("queued", "running") or status in (
                    "READY", "APPROVED", "PUBLISHED", "POSTED"):
                continue
            # A6: waiting/parked row drop-candidate kabhi nahi —
            # park kiya job prune mein udna matlab kaam gayab.
            if st not in ("done", "blocked", "qa_failed", "rendered", ""):
                continue
            ts = _usage_last(item.get("finished_at"), item.get("generated_at"),
                             item.get("updated_at"), item.get("created_at"))
            _drop_candidates.append((ts or "", coll, idx, str(item.get("id") or "")))
    _drop_candidates.sort(key=lambda x: x[0])
    _dropped_ids = {}
    # A5 jad: pehle loop size naapta tha par row hatata nahi tha
    # (removal loop ke baad) — budget paar hote hi SAARE candidate
    # ud jate the. Ab har drop ka serialized size ghata kar hisaab.
    _cur_size = _serialized_size(state)
    for _ts, coll, idx, iid in _drop_candidates:
        if _cur_size <= int(max_bytes):
            break
        _items = state.get(coll)
        _row_size = _serialized_size(_items[idx]) \
            if isinstance(_items, list) and idx < len(_items) else 0
        _dropped_ids.setdefault(coll, set()).add(idx)
        info["dropped"].append(iid)
        if _row_size > 0:
            _cur_size -= _row_size + 1
    for coll, idxs in _dropped_ids.items():
        items = state.get(coll)
        if isinstance(items, list):
            state[coll] = [it for i, it in enumerate(items) if i not in idxs]
    after = _serialized_size(state)
    info["after"] = after
    if after > _MAX_RESPONSE_BYTES:
        info["over_cap"] = True
        raise RuntimeError(
            "app_state 5 MiB cap se bada hai prune ke baad bhi "
            f"({after} bytes) — likhai roki, data kaat kar nahi bheja")
    return info


def reviewable_item(item, require_done=True):
    """A12: EK reviewable kasauti — gate, carry, cleanup teeno yahi.
    package_ready + remote_verified + https media + approval (bool
    True ya dict pending/probe/remote/package) + fallback caption.
    require_done=False sirf cleanup protection ke liye."""
    if not isinstance(item, dict):
        return False
    if require_done and str(
            item.get("generation_status") or "").strip().lower() \
            not in ("done", "rendered"):
        return False
    if str(item.get("render_fallback") or "").strip() and \
            item.get("render_fallback_captions_ok") is not True:
        return False
    _ap = item.get("approval_pending")
    _ap_ok = _ap is True or (
        isinstance(_ap, dict)
        and _ap.get("status") == "pending"
        and _ap.get("probe_ok") is True
        and _ap.get("remote_verified") is True
        and _ap.get("package_ready") is True)
    _media = str(item.get("media_url") or item.get("video_url")
                 or item.get("audio_url") or "")
    return (item.get("package_ready") is True
            and item.get("remote_verified") is True
            and _ap_ok
            and _media.startswith("https://"))


def _approval_ready_package(item):
    return reviewable_item(item, require_done=False)

def cleanup_stale_approval(state):
    """Purane khamosh/placeholder Approval card requeue karo.

    Nayi gated reel khamosh done nahi ho sakti, par purani/preview/
    ingest card Approval mein kachra dikhati hain (20 Dec). Aisi
    card READY/approval se hata kar queued karo taaki dobara bane.
    Wapas requeue hue id ki list."""
    out = []
    if not isinstance(state, dict):
        return out
    # Approval-ready package + uska juda counterpart (post<->job)
    # kabhi requeue/strip nahi hoga, caption/voice shape kuch bhi
    # ho — safai sirf kharab/placeholder card ke liye hai.
    _protected_ids = set()
    for coll in ("posts", "generation_jobs"):
        for item in state.get(coll) or []:
            if _approval_ready_package(item):
                for _k in ("id", "post_id"):
                    if item.get(_k):
                        _protected_ids.add(str(item[_k]))
    for coll in ("posts", "generation_jobs"):
        for item in state.get(coll) or []:
            if not isinstance(item, dict):
                continue
            if _approval_ready_package(item) or (
                    {str(item.get("id") or ""),
                     str(item.get("post_id") or "")}
                    - {""}) & _protected_ids:
                continue
            _visible = (item.get("status") == "READY"
                        or item.get("approval_pending")
                        or item.get("preview_only") is True)
            if not _visible:
                continue
            _cap = str(item.get("caption") or "")
            _topic = str(item.get("topic") or "")
            _audio = item.get("audio") if isinstance(
                item.get("audio"), dict) else {}
            _kind = str(item.get("generation_kind")
                        or item.get("reel_kind")
                        or item.get("kind") or "").lower()
            _is_song = _kind in ("song", "song_reel", "song_master",
                                 "song_video", "gaana", "song_long",
                                 "song_teaser", "long_song")
            _is_photo = _kind in ("photo_post", "photo", "image")
            _ch = str(item.get("channel") or "")
            _voice_ok = (_audio.get("voice") is True
                         or item.get("voice") is True)
            _videoish = bool(item.get("video_url")
                             or item.get("media_url")) or _kind in (
                "reel", "video", "shayari", "bakchodi", "ramtech",
                "editing", "comedy")
            # Purana card bina audio field ke bhi khamosh mana
            # jayega: video card par awaaz ka saboot (voice=True)
            # na ho toh Approval mein nahi rahega. Photo post aur
            # gaana isse bahar hain.
            _silent = (not _is_song and not _is_photo
                       and not _voice_ok
                       and (_audio.get("voice") is False
                            or item.get("voice") is False
                            or _videoish))
            _cap_bad = (
                _ch in ("snap", "editing", "ramtech")
                and not _is_song
                and ("problem:" in _cap
                     or _cap.strip().lower().startswith("video ")
                     or (_topic and _cap.startswith(_topic))))
            _bad = (
                str(item.get("script") or "").startswith("SEED PENDING")
                or _cap_bad or _silent)
            if not _bad:
                continue
            item["status"] = "MAKING"
            item["generation_status"] = "queued"
            # A22: requeue par retry/resume ginati reset — warna
            # purani ginati se turant blocked/resume-seema lagti thi.
            item["retry_count"] = 0
            item["resume_count"] = 0
            item["fix_resume_count"] = 0
            item.pop("fix_resumed_on", None)
            item.pop("approval_pending", None)
            item["preview_only"] = False
            for _f in ("media_url", "video_url", "audio_url",
                       "upload_status", "remote_verified",
                       "package_ready", "approval_ready",
                       "audio", "voice"):
                item.pop(_f, None)
            item["ready_blocked_wajah"] = (
                "purana khamosh/placeholder card requeue (20 Dec safai)")
            if str(item.get("script") or "").startswith("SEED PENDING"):
                item["script"] = ""
            out.append(str(item.get("id") or ""))
    return out


def _package_proof(result, kind, photo_route_ok=True):
    """Ek kasauti (A1/A2): done package asal reviewable hai kya.

    Posts aur generation_jobs dono copy yahi kasauti — pehle sirf
    posts-copy par package_ready banta tha, job-only ready item
    carry/cleanup-protection se bahar tha. Kasauti: remote_verified
    + sha256 + bytes + https media + approval_pending (bool True ya
    dict pending) + video kind par probe_ok + song package poora
    https upload. Wapas (ok, wajah_list, pkg_ok)."""
    kind = str(kind or "").strip().lower()
    _ap = result.get("approval_pending")
    _sha_ok = bool(re.fullmatch(
        r"sha256-[0-9a-f]{64}", str(result.get("media_sha256") or "")))
    _bytes_ok = (isinstance(result.get("media_bytes"), int)
                 and not isinstance(result.get("media_bytes"), bool)
                 and result["media_bytes"] > 0)
    # A2: probe har kind par. A3: bool approval trusted roop hai —
    # gate/carry maante hain, package kasauti bhi maane warna bool
    # wala done carry kabhi nahi hoga.
    _probe_ok = _ap is True or (
        isinstance(_ap, dict) and _ap.get("probe_ok") is True)
    _approval_ok = _ap is True or (
        isinstance(_ap, dict) and _ap.get("status") == "pending")
    _so = result.get("song_outputs")
    _is_song = kind in ("song", "song_reel", "song_video",
                        "gaana_video") or (isinstance(_so, dict)
                                           and bool(_so))
    _pkg_ok = True
    if _is_song:
        _so = _so if isinstance(_so, dict) else {}
        _pkg_ok = all(
            isinstance(_so.get(_k), dict)
            and str(_so[_k].get("media_url") or "").startswith("https://")
            and _so[_k].get("upload_status") == "uploaded"
            and _so[_k].get("remote_verified") is True
            for _k in ("teaser", "long", "mp3"))
    _media_ok = any(
        str(result.get(_f) or "").startswith("https://")
        for _f in ("media_url", "video_url", "audio_url")) or _pkg_ok \
        and _is_song
    _wajah = []
    if result.get("remote_verified") is not True:
        _wajah.append("remote_verified nahi")
    if not _sha_ok:
        _wajah.append("media_sha256 nahi/galat")
    if not _bytes_ok:
        _wajah.append("media_bytes nahi")
    if not _probe_ok:
        _wajah.append("probe_ok nahi")
    if not _approval_ok:
        _wajah.append("approval_pending nahi")
    if not _media_ok:
        _wajah.append("https media_url nahi")
    if not _pkg_ok:
        _wajah.append("song package teaser/long/mp3 "
                      "upload+verify adhoora")
    if kind in ("photo_post", "photo-post") and not photo_route_ok:
        _wajah.append("photo route proof nahi")
    return (not _wajah), _wajah, _pkg_ok


def ensure_ready_posts_from_jobs(state):
    """Verified done job-only items ko READY posts mein lao (permanent).

    Run96: snap-song + ready reels state mein done + approval_pending
    the par state["posts"] mein unka READY post hi nahi tha — Approval
    tab/posts khaali. Ye repair har nightly pass ke baad chalta hai,
    sirf strong proof wale items (remote_verified + approval_pending +
    https media; song par teen output proof) aur duplicate id nahi
    banata. Wapas: kitne naye READY posts bane.
    """
    if not isinstance(state, dict):
        return 0
    jobs = state.get("generation_jobs")
    if not isinstance(jobs, list):
        return 0
    posts = state.get("posts")
    if not isinstance(posts, list):
        posts = []
        state["posts"] = posts
    known = set()
    for p in posts:
        if isinstance(p, dict):
            for k in ("id", "post_id"):
                if p.get(k):
                    known.add(str(p.get(k)))
    added = 0
    for j in jobs:
        if not isinstance(j, dict):
            continue
        if str(j.get("generation_status") or "").strip().lower() != "done":
            continue
        jid = str(j.get("id") or "")
        if not jid or jid in known:
            continue
        kind = str(j.get("kind") or j.get("generation_kind") or "").strip().lower()
        if kind in ("thumbnail", "image", "photo", "tasveer"):
            continue
        if j.get("remote_verified") is not True \
                or not j.get("approval_pending"):
            continue
        if not str(j.get("media_url") or "").startswith("https://"):
            continue
        if (kind in ("song", "song_reel", "song_master", "gaana",
                     "gaana_video")
                or str(j.get("reel_kind") or "").strip().lower() == "song"
                or jid.startswith("snap-song-")):
            try:
                import ace_apply as _aa
                if not _aa.remote_song_proof_ok(j):
                    continue
            except Exception:
                continue
        post = copy.deepcopy(j)
        post["id"] = jid
        post["status"] = "READY"
        post["generation_lifecycle"] = "ready"
        if not str(post.get("title") or "").strip():
            post["title"] = str(j.get("topic") or j.get("caption") or jid)
        if not str(post.get("caption") or "").strip():
            post["caption"] = str(post.get("title") or "")
        if not str(post.get("description") or "").strip():
            post["description"] = str(post.get("caption") or "")
        posts.append(post)
        known.add(jid)
        added += 1
    return added


def apply_job_result(state, job_id, result, now=None):
    """Job ka nateeja usi jagah wapas likho jahan se utha tha, aur jude
    hue dusre hisse par bhi: job chala toh job + uska post (post_id),
    post chala toh post + uske job. Warna ek hissa 'queued' reh jata
    aur agle nightly wahi kaam dobara chalta.
    result: {generation_status, media_url, generation_error, ...}.
    Post par analysisNote mein ek saaf line bhi (purani nightly
    generation line badal kar, duplicate nahi)."""
    st = state
    if not isinstance(st, dict) or not isinstance(result, dict):
        return 0
    if not _job_id(job_id):
        return 0  # malformed job_id: kuch nahi chhuo, crash nahi
    normalize_generation_jobs(st)
    # Cycle131: status=["done"]/123 verbatim store hokar job hamesha
    # atka/invisible rehta tha (na queued, na done, lifecycle
    # "['done']"), "DONE" par finished_at/READY kabhi nahi banta
    # tha. Malformed = blocked (missing wala purana default),
    # jaane-pehchane status canonical case mein, ajnabi string
    # ("hold"/"not_queued") aage ki compat ke liye waisi hi.
    _raw_status = result.get("generation_status")
    if not isinstance(_raw_status, str) or not _raw_status.strip():
        status = "blocked"
    else:
        _s = _raw_status.strip()
        if _s.upper() in ("WAITING_FOR_FREE_QUOTA",
                          "WAITING_FOR_FREE_GPU",
                          "WAITING_FOR_LYRICS",
                          "WAITING_FOR_VOCAL_REVIEW",
                          "WAITING_FOR_LYRIC_ALIGNMENT", "QA_FAILED"):
            status = _s.upper()
        elif _s.lower() in ("queued", "running", "rendered",
                            "uploaded", "done", "blocked"):
            status = _s.lower()
        else:
            status = _s
    # Note analysisNote mein sabko dikhta hai — secret/token wala
    # error ya signed URL note mein kabhi kachcha nahi jayega.
    # Redact cap se PEHLE, warna kata hua secret aadha bach jata.
    def _nb(value, cap):
        return _safe_json_string(redact(str(value)), cap)
    note_bits = [_safe_json_string(status, 100)]
    if result.get("route"):
        note_bits.append(f"route: {_nb(result['route'], 200)}")
    if result.get("media_url"):
        note_bits.append(_nb(result["media_url"], 2000))
    elif result.get("artifact"):
        note_bits.append(f"artifact: {_nb(result['artifact'], 2000)}")
    if result.get("generation_note"):
        note_bits.append(_nb(result["generation_note"], 300))
    if result.get("generation_error"):
        note_bits.append(_nb(result["generation_error"], 300))
    note_line = f"{NOTE_PREFIX} {' — '.join(note_bits)}"
    # Jude hue id: job_id khud + job ka post + post ke job
    target_ids = {job_id}
    for job in st.get("generation_jobs") or []:
        if not isinstance(job, dict):
            continue
        if _job_id(job.get("id")) == job_id and _job_id(job.get("post_id")):
            target_ids.add(_job_id(job.get("post_id")))
        if _job_id(job.get("post_id")) == job_id and _job_id(job.get("id")):
            target_ids.add(_job_id(job.get("id")))
    _result_kind = str(result.get("kind") or "").strip().lower()
    if not _result_kind:
        for _container in JOB_CONTAINERS:
            for _candidate in st.get(_container) or []:
                if (isinstance(_candidate, dict)
                        and _job_id(_candidate.get("id")) in target_ids):
                    _result_kind = str(_candidate.get("generation_kind")
                                       or _candidate.get("kind") or "").strip().lower()
                    if _result_kind:
                        break
            if _result_kind:
                break
    _photo_route_ok = True
    _photo_caption_lines = None
    if status == "done" and _result_kind in ("photo_post", "photo-post"):
        _photo_route_ok = _photo_route_proof_ok(result)
        _photo_caption_lines = _photo_caption_lines_ok(result)
        # Saaf photo par caption lines [] hain — khaali list
        # galat nahi hai, None hi proof-missing hai.
        if not _photo_route_ok or _photo_caption_lines is None:
            status = "blocked"
            result = dict(result)
            result["generation_status"] = "blocked"
            result["generation_error"] = (
                "photo provider proof missing/mismatch — Approval READY band")
            note_bits = [_safe_json_string(status, 100)]
            if result.get("route"):
                note_bits.append(f"route: {_nb(result['route'], 200)}")
            note_bits.append(_nb(result["generation_error"], 300))
            note_line = f"{NOTE_PREFIX} {' — '.join(note_bits)}"
    touched = 0
    for container in JOB_CONTAINERS:
        items = st.get(container)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict) \
                    or _job_id(item.get("id")) not in target_ids:
                continue
            # Gate-block par purana verified preview carry: naya
            # result bina preview ke blocked aaye toh pehle se
            # upload+verify hua preview Approval se gayab ho jata
            # tha. Snapshot overwrite se pehle; sirf preview_only
            # + remote_verified + asal media wala hi carry hoga
            # (stale READY/media kabhi wapas nahi).
            _old_preview = None
            if item.get("preview_only") is True \
                    and item.get("remote_verified") is True \
                    and any(isinstance(item.get(_u), str)
                            and item.get(_u).strip()
                            for _u in ("media_url", "video_url",
                                       "audio_url")):
                _old_preview = {
                    _f: copy.deepcopy(item.get(_f))
                    for _f in ("media_url", "video_url",
                               "audio_url", "thumbnail_url",
                               "media_expires_at", "media_bucket",
                               "media_path", "media_sha256",
                               "asset_sha256", "media_bytes",
                               "thumbnail_sha256", "audio", "voice")
                    if item.get(_f) not in (None, "")}
            item["generation_status"] = status
            if result.get("started_at"):
                item["started_at"] = _safe_json_string(result["started_at"], 100)
            elif status == "running" and not item.get("started_at"):
                item["started_at"] = _now_iso(now)
            if status in ("done", "blocked"):
                item["finished_at"] = _now_iso(now)
            if status == "rendered":
                item["rendered_at"] = _now_iso(now)
                # Corrupt retry_count par crash nahi: cap+1 banega,
                # agli find_queued_jobs par blocked (fail-closed).
                item["retry_count"] = _safe_counter(
                    item.get("retry_count")) + 1
                item["upload_status"] = "failed"
            if result.get("media_url") or result.get("video_url") \
                    or result.get("audio_url") or result.get("thumbnail_url"):
                item["uploaded_at"] = _now_iso(now)
                item["upload_status"] = "uploaded"
            _nv = result.get("novelty_variation")
            if isinstance(_nv, int) and not isinstance(_nv, bool) \
                    and 0 <= _nv <= 99:
                item["novelty_variation"] = _nv
            item["generation_lifecycle"] = lifecycle_of(status, item)
            if container == "generation_jobs":
                item["status"] = status     # app ka dusra naam bhi wahi haal
            if result.get("media_url"):
                item["media_url"] = _safe_json_string(result["media_url"], 2000)
            for _f in ("media_bucket", "media_path", "media_expires_at"):
                if result.get(_f):
                    item[_f] = _safe_json_string(result[_f], 2000)
            # App player ke field: thumbnail/audio/video alag se bhi
            # (_cleanPost inhe rakhta hai; sirf media_url se thumbnail
            # poster nahi banta tha).
            for field in ("thumbnail_url", "audio_url", "video_url"):
                if result.get(field):
                    item[field] = _safe_json_string(result[field], 2000)
            if result.get("artifact"):
                item["generation_artifact"] = _safe_json_string(result["artifact"], 2000)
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
                         "media_url", "media_path", "media_bucket",
                         "upload_status", "remote_verified",
                         "remote_size", "ok", "probe")}
                    for k, v in result["song_outputs"].items()
                    if isinstance(v, dict) and v.get("artifact")}
            if result.get("song_wait_status"):
                item["song_wait_status"] = _safe_json_string(
                    result["song_wait_status"], 100)
            item["preview_only"] = result.get("preview_only") is True
            # 26 Dec owner feedback persist: approve/reject + purana
            # format/topic (learning loop isi se format band karta hai).
            if isinstance(result.get("owner_feedback"), dict):
                _ofb = result["owner_feedback"]
                _dec = str(_ofb.get("decision") or "").strip().lower()
                if _dec in ("approve", "reject"):
                    _clean_ofb = {"decision": _dec}
                    for _k in ("reason", "at", "previous_title",
                               "previous_topic", "previous_format",
                               "previous_kind"):
                        _v = _ofb.get(_k)
                        if isinstance(_v, str) and _v.strip():
                            _clean_ofb[_k] = _nb(
                                _v, 300 if _k == "reason" else 220)
                    item["owner_feedback"] = _clean_ofb
                    if _dec == "reject":
                        item["rejected_at"] = (
                            _nb(_ofb.get("at"), 80) if _ofb.get("at")
                            else _now_iso(now))
            if isinstance(result.get("audio"), dict):
                _ra = result["audio"]
                item["audio"] = {
                    "voice": _ra.get("voice") is True,
                    **({"voice_exempt": str(_ra["voice_exempt"])[:80]}
                       if _ra.get("voice_exempt") else {})}
            elif ("generation_status" in result
                    or "media_url" in result
                    or "preview_only" in result):
                # Naye result mein audio nahi aaya toh purana
                # voice=True stale saboot nahi chalega.
                item.pop("audio", None)
                item.pop("voice", None)
            # B24: captions_ok state mein persist — dusre run load
            # par bhi fallback-fail reviewable nahi hoga.
            if "render_fallback" in result:
                item["render_fallback"] = _safe_json_string(
                    result.get("render_fallback") or "", 300)
                item["render_fallback_captions_ok"] = (
                    result.get("render_fallback_captions_ok")
                    if isinstance(result.get(
                        "render_fallback_captions_ok"), bool)
                    else None)
            if isinstance(result.get("visual_reviews"), list):
                item["visual_reviews"] = [
                    {k: r[k] for k in (
                        "line_id", "line", "image_sha256",
                        "subject_match", "photorealistic",
                        "face_status", "detail_ok",
                        "natural_appearance", "anatomy_ok",
                        "text_free", "route", "reason",
                        "vision_opinions")
                     if k in r}
                    for r in result["visual_reviews"][:60]
                    if isinstance(r, dict)]
            if isinstance(result.get("photo_manifest"), list) \
                    and result["photo_manifest"]:
                # Khaali list purana proof na mite (run #83 jaanch).
                item["photo_manifest"] = copy.deepcopy(
                    result["photo_manifest"][:60])
            if isinstance(result.get("photo_report"), list):
                item["photo_report"] = copy.deepcopy(
                    result["photo_report"][:60])
            # 20 Dec approval-render audit: asal lekhak
            # (_photo_proof_summary) LIST likhta hai, dict jaanch se
            # photo_proof state mein kabhi pahuncha hi nahi.
            if isinstance(result.get("photo_proof"), list) \
                    and result["photo_proof"]:
                item["photo_proof"] = [
                    copy.deepcopy(e)
                    for e in result["photo_proof"][:64]
                    if isinstance(e, dict)]
            elif isinstance(result.get("photo_manifest"), list) \
                    and result["photo_manifest"]:
                # run_job photo_proof set nahi karta, sirf manifest;
                # saboot manifest se banao warna Approval khaali.
                item["photo_proof"] = [
                    {k: e.get(k) for k in (
                        "line_id", "status", "provider", "model",
                        "sha256", "prompt_sha256")}
                    if isinstance(e, dict) else {}
                    for e in result["photo_manifest"][:64]]
            _va = result.get("vocal_attempts")
            if isinstance(_va, int) and not isinstance(_va, bool) \
                    and 0 <= _va <= 99:
                item["vocal_attempts"] = _va
            # C12: lyrics-sha + kul ginati carry, warna reset/kul
            # seema agle run mein yaad hi nahi rahegi.
            _vsha = result.get("vocal_attempts_lyrics_sha")
            if isinstance(_vsha, str) and len(_vsha) == 64:
                item["vocal_attempts_lyrics_sha"] = _vsha
            _vtot = result.get("vocal_attempts_total")
            if isinstance(_vtot, int) and not isinstance(_vtot, bool) \
                    and 0 <= _vtot <= 99:
                item["vocal_attempts_total"] = _vtot
            # 4th trial B2: song_improvement persist hi nahi hota
            # tha, sudhra style agli koshish mein kabhi lagta nahi
            # tha. Aur vocal fail par purana kaggle version saaf —
            # warna agli raat wahi kharab take dobara uth jata tha.
            if isinstance(result.get("song_improvement"), dict):
                item["song_improvement"] = copy.deepcopy(
                    result["song_improvement"])
            if isinstance(result.get("song_winner"), dict):
                _sw = result["song_winner"]
                _sw_seed = _sw.get("seed")
                if isinstance(_sw_seed, int) and not isinstance(
                        _sw_seed, bool) and 0 <= _sw_seed <= 2147483647:
                    item["song_winner"] = {
                        "seed": _sw_seed,
                        "style_sha256": str(_sw.get("style_sha256") or "")[:64],
                        "lyrics_sha256": str(_sw.get("lyrics_sha256") or "")[:64],
                        "attempt": _sw.get("attempt"),
                        "score": _sw.get("score"),
                    }
            if isinstance(result.get("song_attempt_log"), list):
                _sal = []
                for _a in result["song_attempt_log"][:12]:
                    if not isinstance(_a, dict):
                        continue
                    _sal.append({
                        "attempt": _a.get("attempt"),
                        "status": str(_a.get("status") or "")[:40],
                        "seed": _a.get("seed"),
                        "style_sha256": str(_a.get("style_sha256") or "")[:64],
                        "lyrics_sha256": str(_a.get("lyrics_sha256") or "")[:64],
                        "score": _a.get("score"),
                        "missing_lines": _a.get("missing_lines"),
                        "whisper_route": str(_a.get("whisper_route") or "")[:60],
                        "whisper_model": str(_a.get("whisper_model") or "")[:60],
                        "whisper_local_fallback":
                            _a.get("whisper_local_fallback") is True,
                        "transcript_snippet": str(
                            _a.get("transcript_snippet") or "")[:200],
                        "duration_sec": _a.get("duration_sec"),
                        "reason": str(_a.get("reason") or "")[:300],
                    })
                if _sal:
                    item["song_attempt_log"] = _sal
            if _va is not None and not result.get(
                    "kaggle_kernel_version"):
                item.pop("kaggle_kernel_version", None)
            if isinstance(result.get("lyrics_record"), dict):
                _lr = result["lyrics_record"]
                # Cycle135: lines=123/True/1.5 (malformed runner JSON)
                # `for r in ... or []` mein TypeError deta tha, woh bhi
                # item mutate hone ke baad — result adhoora, retry par
                # dobara render/quota. Sirf asal list chalegi; malformed
                # par khaali lines, lyrics_id/title aur baaki result
                # fail-soft lagega (metadata par done nahi atkega).
                _lr_lines = _lr.get("lines")
                item["lyrics_record"] = {
                    "lyrics_id": _lr.get("lyrics_id"),
                    "title": _lr.get("title"),
                    "lines": [{"display_text": r.get("display_text"),
                               "singing_text": r.get("singing_text")}
                              for r in (_lr_lines
                                        if isinstance(_lr_lines, list)
                                        else [])
                              if isinstance(r, dict)]}
            for _rf in ("vocal_report", "alignment", "audio_report"):
                if isinstance(result.get(_rf), dict):
                    item[_rf] = {"status": result[_rf].get("status"),
                                 "problems": result[_rf].get("problems"),
                                 "reasons": result[_rf].get("reasons")}
            if isinstance(result.get("song_package"), dict):
                item["song_package"] = {
                    "song_master_id": result["song_package"].get(
                        "song_master_id"),
                    "publishing_permission": False,
                    "registered": result["song_package"].get("registered")}
            # Photo route saboot har photo ke saath (16 Dec)
            for _pf in ("photo_route", "photo_model", "photo_sha256"):
                if result.get(_pf):
                    item[_pf] = _safe_json_string(result[_pf], 200)
            for _pf in ("photo_bytes", "photo_width", "photo_height"):
                _pv = result.get(_pf)
                if isinstance(_pv, int) and not isinstance(_pv, bool) and _pv >= 0:
                    item[_pf] = _pv
            if isinstance(result.get("photo_attempts"), list):
                item["photo_attempts"] = [
                    {"route": _safe_json_string(a.get("route"), 50),
                     "try": a.get("try"), "ok": a.get("ok") is True,
                     "error": _safe_json_string(a.get("error"), 160)}
                    for a in result["photo_attempts"][:12]
                    if isinstance(a, dict)]
            if result.get("audio_sha256"):
                item["audio_sha256"] = _safe_json_string(
                    result["audio_sha256"], 200)
            # Output-proof hisaab state mein pakka (15 Dec): exact
            # SHA/bytes + remote read-back + Approval-pending record.
            if result.get("media_sha256"):
                item["media_sha256"] = _safe_json_string(
                    result["media_sha256"], 200)
                item["asset_sha256"] = item["media_sha256"]
            # Cycle136: media_bytes=True/False/-5 (malformed runner
            # JSON) isinstance(int) pass karke purani sahi value
            # overwrite kar deta tha. Writer hamesha getsize()>=0 ya
            # 0 likhta hai; sirf asal int>=0 (bool nahi) chalega,
            # malformed par purani value fail-soft bachegi.
            _mb = result.get("media_bytes")
            if isinstance(_mb, int) and not isinstance(_mb, bool) \
                    and _mb >= 0:
                item["media_bytes"] = _mb
            if result.get("remote_verified") is True:
                item["remote_verified"] = True
            if result.get("approval_pending") is True:
                # A3: bool approval gayab ho jata tha — carry 0.
                item["approval_pending"] = True
            if isinstance(result.get("approval_pending"), dict):
                _ap = result["approval_pending"]
                item["approval_pending"] = {
                    k: _ap.get(k) for k in
                    ("job_id", "channel", "kind", "sha256", "bytes",
                     "bucket", "path", "rights", "probe_ok",
                     "remote_verified", "package_ready",
                     "status", "created_at")}
            if status != "done":
                item.pop("approval_pending", None)
                item["package_ready"] = False
                # A3: done->waiting par purana remote_verified
                # stale sach bankar bacha rehta tha.
                item["remote_verified"] = False
                if container == "posts" and item.get("status") in (
                        "READY", "APPROVED"):
                    item["status"] = "MAKING"
            if _result_kind in ("photo_post", "photo-post"):
                for _field in ("image_route", "image_model", "image_route_proof",
                               "photo_caption_lines"):
                    item.pop(_field, None)
                if (status == "done" and _photo_route_ok
                        and _photo_caption_lines is not None):
                    _pr = result["image_route_proof"]
                    item["image_route"] = result["image_route"]
                    item["image_model"] = result["image_model"]
                    item["image_route_proof"] = {
                        k: _pr.get(k) for k in (
                            "version", "verified", "source", "route", "model",
                            "source_sha256", "source_bytes", "source_width",
                            "source_height", "prompt_sha256", "seed",
                            "final_sha256", "final_bytes", "final_width",
                            "final_height", "caption_line_count",
                            "caption_lines_sha256", "created_at")}
                    item["photo_caption_lines"] = list(_photo_caption_lines)
            item["generation_error"] = _safe_json_string(
                result.get("generation_error") or "", 2000)
            # A8: structured wajah-code persist
            _rc = result.get("reason_code")
            if isinstance(_rc, str) and _rc.strip():
                item["reason_code"] = _safe_json_string(_rc, 80)
            elif status == "done":
                item.pop("reason_code", None)
            if "thumbnail_error" in result:
                item["thumbnail_error"] = _safe_json_string(
                    result.get("thumbnail_error") or "", 500)
            if result.get("thumbnail_path"):
                item["thumbnail_path"] = _safe_json_string(
                    result.get("thumbnail_path"), 500)
            if result.get("thumbnail_sha256"):
                item["thumbnail_sha256"] = _safe_json_string(
                    result.get("thumbnail_sha256"), 100)
            # 17 Dec gali: blocked apply par purana READY/media bacha
            # rehta tha — Approval mein mara player + jhootha READY.
            if status == "blocked":
                # #41 preview: taaza preview upload ka media review
                # ke liye bachega; purana stale media saaf hoga.
                _mp3_out = (result.get("song_outputs") or {}).get(
                    "mp3") if isinstance(
                        result.get("song_outputs"), dict) else None
                _mp3_url = (_mp3_out.get("media_url")
                            if isinstance(_mp3_out, dict) else "")
                _keep_preview = result.get("preview_only") is True \
                    and bool(result.get("media_url") or _mp3_url)
                for _mf in ("media_url", "video_url", "audio_url",
                            "thumbnail_url", "media_expires_at"):
                    if not (_keep_preview and result.get(_mf)):
                        item[_mf] = ""
                if _keep_preview and _mp3_url and not item.get(
                        "audio_url"):
                    # Teaser/long primary ho ya gate fail — MP3
                    # Approval player mein dikhna hi chahiye.
                    item["audio_url"] = _safe_json_string(_mp3_url, 2000)
                item["thumbnail_sha256"] = ""
                item["package_ready"] = False
                item["remote_verified"] = False
                item["upload_status"] = "failed"
                item.pop("approval_pending", None)
                if not _keep_preview and _old_preview:
                    # Taaza preview nahi aaya, par purana verified
                    # preview hai — wahi carry karo taaki Approval
                    # mein review player bacha rahe. Status blocked
                    # hi rahega, package_ready False, approval_pending
                    # nahi — READY ka jhootha daava nahi banega.
                    for _pf, _pv in _old_preview.items():
                        item[_pf] = _pv
                    item["preview_only"] = True
                    item["remote_verified"] = True
                    item["upload_status"] = "uploaded"
            if status.startswith("WAITING_") or status == "QA_FAILED":
                if not item.get("waiting_since"):
                    item["waiting_since"] = _now_iso(now)
            elif status in ("queued", "running", "done"):
                item.pop("waiting_since", None)
            _kv2 = result.get("kaggle_kernel_version")
            if isinstance(_kv2, int) and not isinstance(_kv2, bool) and _kv2 > 0:
                item["kaggle_kernel_version"] = _kv2
            if isinstance(result.get("unknown_words"), list):
                item["unknown_words"] = [
                    _safe_json_string(w, 60)
                    for w in result["unknown_words"][:40]
                    if isinstance(w, str)]
            if isinstance(result.get("pronunciation_suggestions"), dict):
                item["pronunciation_suggestions"] = {
                    _safe_json_string(k, 60): _safe_json_string(v, 60)
                    for k, v in list(
                        result["pronunciation_suggestions"].items())[:40]
                    if isinstance(k, str) and isinstance(v, str)}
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
                # ChatGPT Generation Fix READY gate: asal file ka
                # SHA + bytes + remote size verify pakka, video/audio
                # par ffprobe bhi. Kuch bhi na mile toh jhootha
                # READY kabhi nahi (pehle remote_verified missing
                # bhi pass ho jata tha).
                _proof_ok, _proof_wajah, _pkg_ok = _package_proof(
                    result, _kind, _photo_route_ok)
                if _kind in ("song", "song_reel", "song_video",
                             "gaana_video") or (
                        isinstance(result.get("song_outputs"), dict)
                        and result.get("song_outputs")):
                    item["package_ready"] = _pkg_ok
                if status == "done":
                    item["package_ready"] = bool(_proof_ok)
                if status == "done" and not _proof_ok:
                    item["ready_blocked_wajah"] = "; ".join(_proof_wajah)
                    result["ready_blocked_wajah"] = item[
                        "ready_blocked_wajah"]
                elif status == "done":
                    item["ready_blocked_wajah"] = ""
                # 20 Dec Approval: placeholder script/caption kabhi
                # card par nahi — khaali/topic-copy/problem-copy
                # caption insaani caption se badlo, har status par.
                if str(item.get("script") or "").startswith("SEED PENDING"):
                    item["script"] = ""
                _cap_now = str(item.get("caption") or "")
                _topic_now = str(item.get("topic") or "")
                if (not _cap_now.strip()
                        or (_topic_now and _cap_now.startswith(_topic_now))
                        or "problem:" in _cap_now
                        or _cap_now.strip().lower().startswith("video ")):
                    _ch_cap = str(item.get("channel") or "")
                    _base_cap = {
                        "snap": "Dil ki baat, seedhe shabdon mein",
                        "editing": "Ek edit, poora farak — apni photo bhejo, reel banao",
                        "ramtech": "Chhote business ke liye aasaan digital hal — concept demo",
                    }.get(_ch_cap, "Nayi reel, dekho aur batao kaisi lagi")
                    _tags_cap = {
                        "snap": "#SnapBakchod #shayari #studentlife",
                        "editing": "#FrameWala #photoediting #beforeafter",
                        "ramtech": "#RamTechLabs #smallbusiness #website",
                    }.get(_ch_cap, "#reels")
                    item["caption"] = _base_cap + " " + _tags_cap
                if status == "done" and _proof_ok:
                    # Final jaanch 19 Dec: metadata Approval se
                    # PEHLE bharo — pehle posting samay growth_pack
                    # bharta tha, Rishabh khaali metadata approve
                    # karta aur post bhare hue se hota tha.
                    _mt = str(item.get("title") or "")
                    _seed_ph = (
                        item.get("seed_placeholder") is True
                        or _mt.strip().lower().startswith("[seed]")
                        or _mt.strip() == "Test reel — asal MP4 saboot")
                    # 20 Dec: caption/desc mein topic/prompt verbatim
                    # ho toh seed ho ya na ho, asal metadata se badlo.
                    _topic_s = str(item.get("topic") or "")
                    if _topic_s and str(
                            item.get("description") or "").startswith(
                                _topic_s):
                        item["description"] = ""
                    if _topic_s and str(
                            item.get("caption") or "").startswith(
                                _topic_s):
                        item["caption"] = ""
                    if _seed_ph:
                        _mt = ""
                        if str(item.get("description") or "") == "":
                            item["description"] = ""
                        if str(item.get("caption") or "") == "":
                            item["caption"] = ""
                        item["seed_placeholder"] = False
                    _md = str(item.get("description") or "")
                    _mc = str(item.get("caption") or "")
                    _mg = item.get("tags")
                    if (not _mt.strip() or not _md.strip()
                            or not _mc.strip()
                            or not (isinstance(_mg, list) and _mg)):
                        try:
                            import growth_pack as _gp2
                            _pack2 = _gp2.youtube_pack(
                                str(item.get("channel") or "snap"),
                                str(item.get("topic") or _mt
                                    or "video")[:200],
                                (_mt or _mc or "Nayi reel")[:200])
                            if not _mt.strip() and _pack2.get("titles"):
                                item["title"] = _pack2["titles"][0]
                            if not _md.strip():
                                item["description"] = \
                                    _pack2.get("description") or ""
                            if not (isinstance(_mg, list) and _mg):
                                item["tags"] = _pack2.get("tags") or []
                            if not _mc.strip():
                                _tagline = " ".join(
                                    "#" + str(t).replace(" ", "")
                                    for t in (item.get("tags") or [])[:8])
                                item["caption"] = (
                                    str(item.get("title") or "")
                                    + ("\n" + _tagline
                                       if _tagline else "")).strip()
                        except Exception as _me:
                            item["metadata_pack_error"] = (
                                f"{type(_me).__name__}: {_me}")[:300]
                if status == "done" and _proof_ok and _kind not in ("thumbnail", "image") \
                        and (result.get("video_url")
                             or result.get("audio_url")
                             or (result.get("media_url")
                                 and _kind in ("reel", "song", "template", "",
                                               "photo_post"))) \
                        and item.get("status") not in (
                            "APPROVED", "PUBLISHED", "POSTED"):
                    item["status"] = "READY"
                    item["generation_lifecycle"] = "ready"
                lines = [ln for ln in
                         str(item.get("analysisNote") or "").splitlines()
                         if not ln.startswith(NOTE_PREFIX)]
                lines.append(note_line)
                item["analysisNote"] = "\n".join(lines)
            if container == "generation_jobs" and status == "done":
                # A1: job-copy par bhi wahi kasauti — job-only done
                # ready item carry + cleanup-protection payega.
                _jk = str(result.get("kind")
                          or item.get("generation_kind")
                          or item.get("kind") or "").lower()
                _jok, _jwajah, _jpkg = _package_proof(
                    result, _jk, _photo_route_ok)
                item["package_ready"] = bool(_jok)
                item["ready_blocked_wajah"] = (
                    "" if _jok else "; ".join(_jwajah))
                if not _jok:
                    result["ready_blocked_wajah"] = \
                        item["ready_blocked_wajah"]
                elif _jk not in ("thumbnail", "image") and (
                        result.get("video_url")
                        or result.get("audio_url")
                        or result.get("media_url")
                        or _jpkg):
                    # Materialize READY post when job-only done item
                    # has no matching entry in state["posts"] yet, so
                    # Approval tab + post queue always receive it.
                    _posts_list = st.get("posts")
                    if _posts_list is None:
                        _posts_list = []
                        st["posts"] = _posts_list
                    if isinstance(_posts_list, list):
                        _pid = str(item.get("post_id")
                                   or item.get("id") or "")
                        _has_post = any(
                            isinstance(p, dict)
                            and str(p.get("id") or "") in (
                                {_pid} | target_ids)
                            for p in _posts_list)
                        if not _has_post and _pid:
                            _new_post = dict(item)
                            _new_post["id"] = _pid
                            _new_post["status"] = "READY"
                            _new_post["generation_lifecycle"] = "ready"
                            _new_post.setdefault(
                                "title",
                                str(item.get("topic")
                                    or item.get("caption")
                                    or _pid))
                            if not str(_new_post.get("caption") or "").strip():
                                _new_post["caption"] = str(
                                    _new_post.get("title") or "")
                            _posts_list.append(_new_post)
                            item["post_id"] = _pid
                            item["generation_lifecycle"] = "ready"
            touched += 1
    if status == "done":
        _ready_ids = {p.get("id") for p in st.get("posts") or []
                      if isinstance(p, dict) and p.get("status") == "READY"
                      and p.get("id") in target_ids}
        if _ready_ids:
            for job in st.get("generation_jobs") or []:
                if isinstance(job, dict) and job.get("id") in target_ids:
                    job["generation_lifecycle"] = "ready"
    # Cycle52 apply (16 Dec): photo-post novelty hash persisted
    # store mein jodo — sirf done par, sirf 64-hex lowercase string
    # par. Key absent ho toh nayi list; list ho toh dedupe+cap1000
    # append; present-par-malformed (None/string/dict) ho toh haath
    # NAHI (malformed-skip, upar se nayi list bana kar saboot nahi
    # mitana). Non-string novelty_hash par crash nahi, ignore.
    _novelty = result.get("novelty_hash")
    if status == "done" and isinstance(_novelty, str) and re.fullmatch(
            r"[0-9a-f]{64}", _novelty):
        if "photoPostSeenHashes" not in st:
            st["photoPostSeenHashes"] = [_novelty]
        elif isinstance(st["photoPostSeenHashes"], list):
            _cur = [h for h in st["photoPostSeenHashes"]
                    if isinstance(h, str)
                    and re.fullmatch(r"[0-9a-f]{64}", h)]
            if _novelty not in _cur:
                _cur.append(_novelty)
            st["photoPostSeenHashes"] = _cur[-1000:]
    st["updatedAt"] = _now_iso(now)
    return touched


def renew_signed_urls(state, signer, now=None, within_hours=48):
    """Signed URL expiry se pehle bucket/path se renew karo.

    signer(bucket, object_path) -> {url} ya {error}. Bucket/path na ho
    toh item chhua nahi jata (purana URL hi sach hai, naya jhooth nahi).
    Ek hi path ke saare post/job ek saath naye URL par jate hain."""
    if not callable(signer) or not isinstance(state, dict):
        return {"renewed": 0, "failed": [], "skipped_no_path": 0}
    import datetime as _dt
    import math as _math
    # Cycle130: malformed now/within_hours crash karte the (now="..."
    # AttributeError, within_hours="48"/None TypeError, True=1 ghanta,
    # bada negative expired URL ka renew chup-chaap band). Galat type
    # par default, range clamp — renew kabhi crash se na ruke.
    if not isinstance(now, _dt.datetime):
        now = _dt.datetime.now(_dt.timezone.utc)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=_dt.timezone.utc)
    else:
        now = now.astimezone(_dt.timezone.utc)
    if (isinstance(within_hours, bool)
            or not isinstance(within_hours, (int, float))
            or not _math.isfinite(within_hours)):
        within_hours = 48
    within_hours = min(max(within_hours, 0), 24 * 30)
    horizon = now + _dt.timedelta(hours=within_hours)
    renewed, failed, skipped = 0, [], 0
    cache = {}
    for container in JOB_CONTAINERS:
        for item in state.get(container) or []:
            if not isinstance(item, dict):
                continue
            # Cycle130: bucket/path list/dict str() se launder hokar
            # signer ko "['b']"/"['a.mp4']" jata tha aur galat path ka
            # signed URL asal URL par likh jata tha. Sirf asal string.
            bucket = item.get("media_bucket")
            path = item.get("media_path")
            bucket = bucket if isinstance(bucket, str) else ""
            path = path if isinstance(path, str) else ""
            if not (_safe_path_component(bucket) and "/" not in bucket) or not _safe_path_component(path):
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
                    cache[key] = {"error": _safe_json_string(str(e), 200)}
            got = cache[key]
            if isinstance(got, dict) and got.get("url"):
                new_url = got["url"]
                if not (isinstance(new_url, str) and new_url.startswith("https://")
                        and _validate_url_host(new_url)):
                    failed.append({"id": item.get("id"),
                                   "error": "renewed URL unsafe"})
                    continue
                _old_media_url = item.get("media_url")
                _fails_before = len(failed)
                item["media_url"] = new_url
                # Song package ke long/MP3 signed URL bhi 7 din mein
                # expire hote hain — pehle sirf primary renew hota
                # tha, Approval mein long/MP3 player mar jata tha.
                _so_r = item.get("song_outputs")
                if isinstance(_so_r, dict):
                    for _o in _so_r.values():
                        if not isinstance(_o, dict):
                            continue
                        _ob = _o.get("media_bucket") \
                            if isinstance(_o.get("media_bucket"), str) \
                            else ""
                        _op = _o.get("media_path") \
                            if isinstance(_o.get("media_path"), str) \
                            else ""
                        if not (_safe_path_component(_ob)
                                and "/" not in _ob) \
                                or not _safe_path_component(_op):
                            continue
                        if (_ob, _op) == key:
                            _o["media_url"] = new_url
                            continue
                        if (_ob, _op) not in cache:
                            try:
                                cache[(_ob, _op)] = signer(_ob, _op) or {}
                            except Exception as e:  # noqa: BLE001
                                cache[(_ob, _op)] = {
                                    "error": _safe_json_string(str(e), 200)}
                        _og = cache[(_ob, _op)]
                        if isinstance(_og, dict) and isinstance(
                                _og.get("url"), str) and _og["url"].startswith(
                                "https://") and _validate_url_host(_og["url"]):
                            _o["media_url"] = _og["url"]
                            renewed += 1
                        else:
                            failed.append({
                                "id": item.get("id"),
                                "error": "song output signed URL "
                                         "renew fail"})
                # Kind wala player field bhi wahi purana signed URL
                # rakhta tha — par sirf wahi field badlo jiska path
                # primary se mile. Pehle har token wala field primary
                # URL se badal jata tha: MP3 player WAV ban jata tha.
                _so_now = item.get("song_outputs")
                for _f, _ok in (("video_url", "long"),
                                ("audio_url", "mp3"),
                                ("thumbnail_url", None)):
                    _cur = item.get(_f)
                    if not (_cur and "token=" in str(_cur)):
                        continue
                    _cur_path = urllib.parse.unquote(
                        urllib.parse.urlparse(str(_cur)).path)
                    if str(_cur) == str(_old_media_url) or \
                            _cur_path.endswith("/" + path) or \
                            _cur_path.endswith(path):
                        item[_f] = new_url
                        continue
                    _out = (_so_now.get(_ok)
                            if _ok and isinstance(_so_now, dict)
                            else None)
                    if isinstance(_out, dict):
                        _op = _out.get("media_path")
                        if (isinstance(_op, str) and _op
                                and _cur_path.endswith(_op)
                                and _out.get("media_url")):
                            item[_f] = _out["media_url"]
                    # Path na mile toh haath nahi — dusri file ka
                    # URL player mein kabhi nahi jayega.
                # Teesri trial: song long renew fail par bhi
                # expires +7 din ho jata tha, mara link 5 din
                # renewal se bahar reh jata tha. Aadha fail =
                # expires wahi, agla run phir try karega.
                if len(failed) == _fails_before:
                    item["media_expires_at"] = (
                        now + _dt.timedelta(days=7)).isoformat()
                renewed += 1
            else:
                failed.append({"id": item.get("id"),
                               "error": _safe_json_string(
                                   got.get("error") if isinstance(got, dict)
                                   else "signed URL nahi bana", 200)})
    return {"renewed": renewed, "failed": failed, "skipped_no_path": skipped}

