import datetime
import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

TR_FEEDS = [
    ("Google Haberler TR", "https://news.google.com/rss/search?q=siber+g%C3%BCvenlik+OR+fidye+yaz%C4%B1l%C4%B1m+OR+veri+ihlali+OR+zafiyet&hl=tr&gl=TR&ceid=TR:tr"),
    ("USOM", "https://www.usom.gov.tr/rss/duyurular.xml"),
    ("Siber Bülten", "https://siberbulten.com/feed/"),
    ("Threatory TR", "https://threatorytr.com/rss"),
    ("Webtekno", "https://www.webtekno.com/rss.xml"),
    ("ShiftDelete", "https://shiftdelete.net/feed"),
    ("DonanımHaber", "https://www.donanimhaber.com/rss/tum/"),
]

EN_FEEDS = [
    ("The Hacker News", "https://feeds.feedburner.com/TheHackersNews"),
    ("BleepingComputer", "https://www.bleepingcomputer.com/feed/"),
    ("SecurityWeek", "https://feeds.feedburner.com/securityweek"),
    ("Dark Reading", "https://www.darkreading.com/rss.xml"),
    ("The Record", "https://therecord.media/feed"),
    ("CyberScoop", "https://cyberscoop.com/feed/"),
    ("Help Net Security", "https://www.helpnetsecurity.com/feed/"),
    ("Krebs on Security", "https://krebsonsecurity.com/feed/"),
    ("Malwarebytes", "https://www.malwarebytes.com/blog/feed/index.xml"),
    ("Unit 42", "https://unit42.paloaltonetworks.com/feed/"),
    ("CISA", "https://www.cisa.gov/cybersecurity-advisories/all.xml"),
]

# Kullanıcının paylaştığı referans videolar (her zaman arşivde kalır)
SEED_VIDEOS = [
    {
        "id": "Za7CbWkS9WM",
        "channel": "Bebar Bilim",
        "title": "Kuantum Kıyameti: Kuantum Bilgisayar Bütün Şifreleri Kırdığında",
        "date": "13.12 00:00",
        "ts": 1797110400,
        "url": "https://youtu.be/Za7CbWkS9WM",
    },
    {
        "id": "Q3Q526CvRUg",
        "channel": "Bebar Bilim",
        "title": "Bu Hafta Dünya Değişti - Kriptografi ve Yapay Zeka",
        "date": "03.12 00:00",
        "ts": 1796246400,
        "url": "https://youtu.be/Q3Q526CvRUg",
    },
    {
        "id": "F1QNk9lABwI",
        "channel": "siberköprü",
        "title": "Şifre Kırma Sanatı | Kriptografi Nedir?",
        "date": "06.07 00:00",
        "ts": 1751750400,
        "url": "https://youtu.be/F1QNk9lABwI",
    },
]

# İsteğe bağlı canlı kanal RSS listesi: ("Kanal Adı", "UC...", filtre_aktif_mi)
YT_CHANNELS: list[tuple[str, str, bool]] = []

CYBER_POSITIVE = {
    "siber": 3, "güvenlik": 2, "guvenlik": 2, "zafiyet": 4, "fidye": 4,
    "veri ihlali": 5, "sızıntı": 3, "hacker": 4, "korsan": 3, "kimlik avı": 4,
    "phishing": 4, "malware": 4, "ransomware": 5, "exploit": 5, "cve": 5,
    "ddos": 4, "zero-day": 5, "sıfır gün": 5, "yama": 3, "patch": 3,
    "botnet": 4, "trojan": 4, "spyware": 4, "casus yazılım": 4, "advisory": 4,
    "apt": 4, "soc": 3, "siem": 3, "edr": 3, "firewall": 3, "kimlik": 2,
    "şifre": 2, "2fa": 3, "mfa": 3, "usom": 5, "cisa": 5, "kriptografi": 4,
    "saldırı": 3, "tehdit": 3, "casusluk": 4, "şifreleme": 3,
}

BLOCK_KEYWORDS = (
    "hyundai", "skoda", "euro ncap", "ncap", "otomobil", "araba", "suv", "sedan",
    "gta 6", "gta6", "oyun", "gameplay", "fragman", "trailer", "starship", "roket",
    "futbol", "maç", "transfer", "dizi", "film", "magazin", "indirim", "kampanya",
    "iphone", "galaxy", "pura 100", "kamera", "batarya", "şarj", "kulaklık",
)

VIDEO_KEYWORDS = (
    "siber", "cyber", "güvenlik", "security", "hack", "hacker", "zafiyet",
    "vulnerability", "cve", "ransomware", "fidye", "şifreleme", "encryption",
    "kriptografi", "yapay zeka", "ai", "ağ", "network", "linux", "veri",
)

TAGS = [
    ("Zero-Day / CVE", ("zero-day", "sıfır gün", "cve-", "zafiyet", "vulnerability", "patch", "yama")),
    ("Ransomware", ("ransomware", "fidye", "lockbit", "clop")),
    ("Veri İhlali", ("breach", "leak", "veri ihlali", "exposed", "records", "sızıntı")),
    ("Phishing / IAM", ("phishing", "kimlik avı", "credential", "mfa", "sso", "oauth")),
    ("Malware / APT", ("malware", "trojan", "spyware", "botnet", "apt", "rat", "stealer")),
    ("Advisory", ("advisory", "cisa", "usom", "alert", "uyarı", "bildirim")),
]

UA = "CyberWeerBot/3.4 (+https://cyberweer.github.io)"


def clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def detect_tag(text: str, default_tag: str) -> str:
    low = text.lower()
    for label, keys in TAGS:
        if any(k in low for k in keys):
            return label
    return default_tag


def cyber_score(text: str) -> int:
    low = text.lower()
    if any(bad in low for bad in BLOCK_KEYWORDS):
        if not re.search(r"\bcve-\d{4}-\d+\b|ransomware|advisory|usom", low):
            return -100
    score = 0
    for kw, pts in CYBER_POSITIVE.items():
        if re.search(r"\b" + re.escape(kw) + r"\b", low):
            score += pts
    return score


def is_clean_cyber_item(item: dict) -> bool:
    return cyber_score((item or {}).get("title", "")) >= 2


def parse_dt(raw: str, tz: ZoneInfo) -> datetime.datetime:
    now = datetime.datetime.now(tz)
    if not raw:
        return now
    s = raw.strip()
    for fn in (
        lambda x: datetime.datetime.fromisoformat(x.replace("Z", "+00:00")),
        parsedate_to_datetime,
    ):
        try:
            dt = fn(s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.timezone.utc)
            return dt.astimezone(tz)
        except Exception:
            pass
    return now


def fetch_xml(url: str) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.read()
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        print(f"[WARN] {url}: {e}")
        return None


def local(tag: str) -> str:
    return tag.split("}", 1)[-1].lower()


def parse_feed(xml_bytes: bytes, source: str, tz: ZoneInfo, default_tag: str, min_score: int) -> list[dict]:
    out = []
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as e:
        print(f"[WARN] XML {source}: {e}")
        return out

    for el in root.iter():
        if local(el.tag) not in ("item", "entry"):
            continue
        title = link = pub = summary = publisher = ""
        for ch in el:
            n = local(ch.tag)
            txt = "".join(ch.itertext()).strip()
            if n == "title" and not title:
                title = clean(txt)
            elif n in ("description", "summary") and not summary:
                summary = clean(txt)
            elif n == "source" and not publisher:
                publisher = clean(txt)
            elif n == "link":
                href = (ch.attrib.get("href") or "").strip()
                rel = (ch.attrib.get("rel") or "alternate").strip()
                if href and rel in ("alternate", ""):
                    link = link or href
                elif txt and not link:
                    link = txt
            elif n in ("pubdate", "published", "updated") and not pub:
                pub = txt
        if not title or not link.startswith(("http://", "https://")):
            continue
        src_label = publisher if (source == "Google Haberler TR" and publisher) else source
        hay = f"{title} {summary}"
        score = cyber_score(hay)
        if score < min_score:
            continue
        dt = parse_dt(pub, tz)
        out.append({
            "source": src_label,
            "tag": detect_tag(hay, default_tag),
            "date": dt.strftime("%d.%m %H:%M"),
            "ts": int(dt.timestamp()),
            "title": title,
            "url": link,
            "_score": score,
        })
    return out


def collect(
    feeds: list[tuple[str, str]],
    tz: ZoneInfo,
    default_tag: str,
    min_score: int,
    limit: int = 36,
    per_source_limit: int = 8,
) -> list[dict]:
    pool, seen = [], set()
    for src, url in feeds:
        raw = fetch_xml(url)
        if not raw:
            continue
        src_items = []
        for it in parse_feed(raw, src, tz, default_tag, min_score):
            key = re.sub(r"\W+", "", it["title"].lower())
            if key in seen:
                continue
            seen.add(key)
            src_items.append(it)
        src_items.sort(key=lambda x: (x["ts"], x["_score"]), reverse=True)
        pool.extend(src_items[:per_source_limit])

    pool.sort(key=lambda x: (x["ts"], x["_score"]), reverse=True)
    for it in pool:
        it.pop("_score", None)
    return pool[:limit]


def collect_videos(tz: ZoneInfo, limit: int = 12) -> list[dict]:
    by_id: dict[str, dict] = {}
    for v in SEED_VIDEOS:
        by_id[v["id"]] = dict(v)

    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "yt": "http://www.youtube.com/xml/schemas/2015",
    }
    for channel_name, channel_id, filter_tech in YT_CHANNELS:
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
        raw = fetch_xml(url)
        if not raw:
            continue
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            continue
        for entry in root.findall("atom:entry", ns):
            vid = entry.findtext("yt:videoId", default="", namespaces=ns).strip()
            title = clean(entry.findtext("atom:title", default="", namespaces=ns))
            pub = entry.findtext("atom:published", default="", namespaces=ns)
            if not vid or not title:
                continue
            if filter_tech and not any(k in title.lower() for k in VIDEO_KEYWORDS):
                continue
            dt = parse_dt(pub, tz)
            by_id[vid] = {
                "id": vid,
                "channel": channel_name,
                "title": title,
                "date": dt.strftime("%d.%m %H:%M"),
                "ts": int(dt.timestamp()),
                "url": f"https://www.youtube.com/watch?v={vid}",
            }

    videos = sorted(by_id.values(), key=lambda x: x.get("ts", 0), reverse=True)
    return videos[:limit]


def load_existing(path: str, default: dict) -> dict:
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    return {**default, **loaded}
        except Exception:
            pass
    return default


def main() -> None:
    tz = ZoneInfo("Europe/Istanbul")
    now = datetime.datetime.now(tz).strftime("%d.%m.%Y %H:%M")

    os.makedirs("data", exist_ok=True)
    news_path = os.path.join("data", "news.json")
    prev_news = load_existing(news_path, {"updated_at": "", "tr": [], "en": []})

    prev_tr = [x for x in prev_news.get("tr", []) if is_clean_cyber_item(x)]
    prev_en = [x for x in prev_news.get("en", []) if is_clean_cyber_item(x)]

    tr = collect(TR_FEEDS, tz, "Siber Güvenlik", min_score=2, limit=36, per_source_limit=10)
    en = collect(EN_FEEDS, tz, "Threat Intel", min_score=2, limit=48, per_source_limit=8)

    payload = {
        "updated_at": now if (tr or en) else prev_news.get("updated_at", ""),
        "tr": tr if tr else prev_tr,
        "en": en if en else prev_en,
    }
    with open(news_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    videos_path = os.path.join("data", "videos.json")
    vids = collect_videos(tz, limit=12)
    v_payload = {
        "updated_at": now,
        "items": vids,
    }
    with open(videos_path, "w", encoding="utf-8") as f:
        json.dump(v_payload, f, ensure_ascii=False, indent=2)

    print(f"[OK] TR={len(payload['tr'])} EN={len(payload['en'])} VIDEOS={len(v_payload['items'])}")


if __name__ == "__main__":
    main()
