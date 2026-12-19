import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.update({f"YT_REFRESH_{c}": "r" for c in ("SNAP","RAMTECH","EDITING")})
os.environ.update({"GOOGLE_CLIENT_ID":"i","GOOGLE_CLIENT_SECRET":"s",
                   **{f"IG_TOKEN_{c}":"t" for c in ("SNAP","RAMTECH","EDITING")}})
import analytics_api as A, comment_dm_engine as C, supabase_sync as S

def token_opener(url, data=None, headers=None, method=None):
    return {"access_token": "acc-" + data["refresh_token"]}
def opener(url, headers=None):
    if "youtubeanalytics" in url:
        return {"columnHeaders":[{"name":n} for n in
                ("video","views","estimatedMinutesWatched","averageViewPercentage","likes","comments","shares","subscribersGained")],
                "rows":[["vid1",100,60,55,5,2,3,1]]}
    if "/insights" in url:
        return {"data":[{"name":"views","values":[{"value":50}]},
                        {"name":"saved","values":[{"value":4}]}]}
    return {"data":[{"id":"ig1","caption":"cap"}]}

posts=[{"id":"p1","channel":"snap","title":"T","status":"POSTED",
        "posted_urls":{"youtube":"https://youtu.be/vid1"}}]
out=A.pull_all_channels(posts=posts, opener=opener, token_opener=token_opener)
assert set(out["channels"])=={"snap","ramtech","editing"}, out["channels"].keys()
assert out["metrics_by_post_id"]["p1"]["views"]==100  # 3 channel mock ek hi vid
assert out["metrics_by_post_id"]["p1"]["avg_percentage_viewed"]==55
assert out["metrics_by_post_id"]["p1"]["retention"] is None  # alag field
st={"posts":[dict(posts[0])]}; A.apply_metrics_to_posts(st,out["metrics_by_post_id"])
assert st["posts"][0]["status"]=="ANALYSED" and st["posts"][0].get("retention") is None

# reply approval + ledger dedupe + dry-run gate
r={"id":"c1","comment_id":"c1","channel":"snap","platform":"instagram",
   "text":"mast","draft":"shukriya","action":"public_reply","status":"PENDING"}
assert C.send_reply(dict(r), state={})["status"]=="blocked"
r["status"]="APPROVED"; state={"replies":[r],"replyLedger":[],"postingFinalOk":True}
assert C.send_reply(r,state=state)["status"]=="dry-run"  # taala band
os.environ.update({"POSTING_ENABLED":"true"})
import datetime as _dt
calls=[]
def send_opener(url,data=None,headers=None,method=None):
    calls.append(url); return {"id":"rep1"}
assert C.send_reply(r,state=state,opener=send_opener,today=_dt.date(2026,12,17))["status"]=="sent"
assert r["status"]=="SENT" and len(calls)==1
r2=dict(r,status="APPROVED"); assert C.send_reply(r2,state=state,opener=send_opener,today=_dt.date(2026,12,17))["status"]=="already-sent"
assert len(calls)==1
os.environ.pop("POSTING_ENABLED")

# nightly drafts -> replies queue dedupe
pack={"prompts":[],"replyDrafts":[{"id":"c9","comment_id":"c9","channel":"snap",
      "platform":"instagram","author":"a","text":"hi","draft":"jawab",
      "dedup_key":"k9","status":"PENDING"}],
      "analytics":{"metrics_by_post_id":{"p1":{"views":7,"retention":30,
      "avg_percentage_viewed":55,"platform":"youtube","external_id":"vid1"}}}}
st2,_=S.merge_pack_into_state({"posts":[dict(posts[0])],"replies":[]},pack)
assert len(st2["replies"])==1 and st2["replies"][0]["needs_approval"]
st3,_=S.merge_pack_into_state(st2,pack); assert len(st3["replies"])==1
assert st3["posts"][0]["views"]==7 and st3["posts"][0]["retention"]==30
print("analytics-reply-p0 PASS")
