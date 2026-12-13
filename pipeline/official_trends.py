"""Trend/research — sirf official raasta, bot scroll/scrape BAN.

Audit ka sahi point: asli IG/YT account par browser bot chalana
shadowban/ban ka risk hai. Isliye:
- Google Trends RSS (bina key, official feed)
- YouTube Data API search.list (YT_API_KEY env ho toh; official)
- Rishabh ke khud save kiye viral reel link/notes (saved_links.json)
Instagram ke liye Graph API insights apne account par hi chalega
(token ke baad) — dusron ki reel scrape kabhi nahi.
"""
import json, os, urllib.parse, urllib.request, xml.etree.ElementTree as ET

def google_trends_in(limit=15):
    url = "https://trends.google.com/trending/rss?geo=IN"
    req = urllib.request.Request(url, headers={"User-Agent": "ChannelManager/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        root = ET.fromstring(r.read())
    out = []
    for item in root.iter("item"):
        title = item.findtext("title")
        if title:
            out.append({"source": "google-trends-rss", "topic": title})
        if len(out) >= limit:
            break
    return out

def youtube_search(query, limit=10):
    key = os.environ.get("YT_API_KEY")
    if not key:
        return [{"source": "youtube-data-api", "error": "YT_API_KEY env mein nahi — skip"}]
    q = urllib.parse.urlencode({"part": "snippet", "type": "video", "q": query,
                                "maxResults": limit, "regionCode": "IN",
                                "relevanceLanguage": "hi", "key": key})
    with urllib.request.urlopen(
            f"https://www.googleapis.com/youtube/v3/search?{q}", timeout=30) as r:
        d = json.loads(r.read())
    return [{"source": "youtube-data-api", "topic": i["snippet"]["title"],
             "channel": i["snippet"]["channelTitle"]} for i in d.get("items", [])]

def saved_links(path="saved_links.json"):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [{"source": "rishabh-saved", **x} for x in json.load(f)]

def collect(queries=("hindi shayari reel", "cafe qr ordering", "wedding editing reel")):
    out = []
    try:
        out += google_trends_in()
    except Exception as e:
        out.append({"source": "google-trends-rss", "error": str(e)})
    for q in queries:
        try:
            out += youtube_search(q)
        except Exception as e:
            out.append({"source": "youtube-data-api", "error": str(e)})
    out += saved_links()
    return out

if __name__ == "__main__":
    print(json.dumps(collect(), ensure_ascii=False, indent=2))
