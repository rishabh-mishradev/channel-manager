"""Run #94 (52827090549) Supabase statement-timeout regression.

Offline fake PostgREST: 57014 pehle, phir safal CAS. Jaanch:
compact UTF-8 body (Hindi \\uXXXX nahi), select=id,updated_at
(poori row wapas nahi), sirf 57014 par bounded retry, baaki 500
par turant fail, timeout khatm hone par saaf error, prune mein
duplicate history-copy dedupe + protected approval row barkarar.
Network nahi, posting taale chhue nahi, secret asal nahi hai.
"""
import copy
import json
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import supabase_sync

PASS = FAIL = 0


def chk(name, cond):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS", name)
    else:
        FAIL += 1
        print("FAIL", name)


ENV = {"SUPABASE_URL": "https://example.supabase.co",
       "SUPABASE_SERVICE_ROLE_KEY": "sb_secret_TEST_do_not_print"}
ROW = "11111111-2222-3333-4444-555555555555"
T0 = "2026-12-31T01:00:00.000000+00:00"
TIMEOUT_BODY = json.dumps(
    {"code": "57014",
     "message": "canceling statement due to statement timeout"})

supabase_sync._sleep = lambda _s: None   # backoff test mein band


class Fake:
    """Ek row; pehle `timeouts` write par 57014, phir asal CAS."""

    def __init__(self, row, timeouts=0, fail_status=None):
        self.row = copy.deepcopy(row)
        self.timeouts = timeouts
        self.fail_status = fail_status
        self.calls = []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, headers, body))
        if method == "GET":
            return 200, json.dumps([self.row])
        if self.fail_status is not None:
            return self.fail_status, '{"code":"XX000","message":"boom"}'
        if self.timeouts > 0:
            self.timeouts -= 1
            return 500, TIMEOUT_BODY
        payload = json.loads(body.decode("utf-8"))
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        if method == "PATCH":
            want_ts = (qs.get("updated_at") or [""])[0][3:]
            if str(self.row["updated_at"]) != want_ts:
                return 200, "[]"
        self.row = {"id": payload["id"], "data": payload["data"],
                    "updated_at": payload["updated_at"]}
        # select=id,updated_at wala chhota jawab (data nahi)
        return (201 if method == "POST" else 200), json.dumps(
            [{"id": self.row["id"],
              "updated_at": self.row["updated_at"]}])


def client(fake):
    return supabase_sync.SupabaseState(env=dict(ENV), opener=fake)


def main():
    base = {"posts": [{"id": "p1", "status": "IDEA",
                       "title": "नई सुबह का गाना"}],
            "postingFinalOk": False, "nightlyPrompts": []}

    # 1. 57014 do baar, phir safal — sync Approval tak pahunche
    fake = Fake({"id": ROW, "data": base, "updated_at": T0},
                timeouts=2)
    c = client(fake)
    state = c.fetch()
    state["approval_ready"] = 5
    r = c.upsert(state)
    patches = [(u, b) for m, u, _h, b in fake.calls if m == "PATCH"]
    chk("57014 retry ke baad upsert safal",
        r["ok"] and r["timeout_retries"] == 2
        and fake.row["data"]["approval_ready"] == 5)
    chk("har PATCH mein select=id,updated_at (poori row nahi)",
        all("select=id,updated_at" in u for u, _b in patches))
    chk("body compact UTF-8, Hindi \\uXXXX nahi",
        all(b"\\u" not in b and "नई सुबह".encode("utf-8") in b
            for _u, b in patches)
        and r["body_bytes"] == len(patches[-1][1]))
    chk("postingFinalOk chhua nahi (band hi raha)",
        fake.row["data"]["postingFinalOk"] is False)

    # 2. Timeout seema paar: saaf error, body bytes + ginati ke saath
    fake = Fake({"id": ROW, "data": base, "updated_at": T0},
                timeouts=99)
    c = client(fake)
    c.fetch()
    try:
        c.upsert(dict(base))
        chk("timeout seema par error", False)
    except RuntimeError as e:
        chk("timeout seema par saaf error + ginati",
            "57014" in str(e) and "timeout_retries 3" in str(e)
            and "body " in str(e))
    chk("retry bounded (1 + 3 = 4 PATCH)",
        len([1 for m, *_ in fake.calls if m == "PATCH"]) == 4)

    # 3. 57014 ke alawa 500 par retry NAHI (asal galti na chhupe)
    fake = Fake({"id": ROW, "data": base, "updated_at": T0},
                fail_status=500)
    c = client(fake)
    c.fetch()
    try:
        c.upsert(dict(base))
        chk("gair-timeout 500 error", False)
    except RuntimeError:
        chk("gair-timeout 500 turant fail, ek hi PATCH",
            len([1 for m, *_ in fake.calls if m == "PATCH"]) == 1)

    # 4. Prune: duplicate history copy saaf, aakhri copy + protected
    #    approval-ready row barkarar
    hist = ["h%064d" % i for i in range(270)]
    big = {
        "nightlyPrompts": [
            {"id": "n%d" % i, "prompt_history": list(hist),
             "hook_history": {"snap": ["hook"] * 60}}
            for i in range(6)],
        "posts": [{"id": "ready1", "status": "READY",
                   "generation_status": "done",
                   "package_ready": True,
                   "remote_verified": True,
                   "approval_pending": True,
                   "media_url": "https://example.supabase.co/x.mp4",
                   "script": "नई सुबह " * 500}],
        "postingFinalOk": False}
    info = supabase_sync.prune_state(big, max_bytes=20000)
    prompts = big["nightlyPrompts"]
    chk("prune duplicate history copy saaf, aakhri barkarar",
        all("prompt_history" not in p for p in prompts[:-1])
        and prompts[-1]["prompt_history"] == hist
        and info["trimmed"].get("nightlyPromptHistoryCopies") == 5)
    chk("protected approval-ready post prune mein nahi hata",
        [p["id"] for p in big["posts"]] == ["ready1"]
        and big["postingFinalOk"] is False)
    hashes, _hooks = supabase_sync.extract_histories(big)
    chk("extract_histories aakhri copy se history wapas",
        hashes[-3:] == hist[-3:])

    print(f"TOTAL {PASS} pass {FAIL} fail")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
