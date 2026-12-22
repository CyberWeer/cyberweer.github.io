import datetime
import html
import json
import os
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

MAX_AGE_DAYS = 30
VIDEO_PAGES_MAX = 10
VIDEOS_PER_PAGE = 6
MAX_VIDEOS_PER_LANG = VIDEO_PAGES_MAX * VIDEOS_PER_PAGE  # 60

MYNET_CYBER_URL = "https://www.mynet.com/haberler/siber-guvenlik"

TR_FEEDS = [
    ("USOM", "https://www.usom.gov.tr/rss/duyurular.xml"),
    ("Siber Bülten", "https://siberbulten.com/feed/"),
    ("Threatory TR", "https://threatorytr.com/rss.xml"),
    ("Google Haberler TR", "https://news.google.com/rss/search?q=siber+g%C3%BCvenlik+OR+fidye+yaz%C4%B1l%C4%B1m+OR+veri+ihlali+OR+zafiyet+OR+kvkk&hl=tr&gl=TR&ceid=TR:tr"),
    ("Google Haberler TR", "https://news.google.com/rss/search?q=siber+sald%C4%B1r%C4%B1+OR+hacker+OR+kimlik+av%C4%B1+OR+usom&hl=tr&gl=TR&ceid=TR:tr"),
    ("Webtekno", "https://www.webtekno.com/rss.xml"),
    ("ShiftDelete", "https://shiftdelete.net/feed"),
    ("DonanımHaber", "https://www.donanimhaber.com/rss/tum/"),
]

EN_FEEDS = [
    ("CISA", "https://www.cisa.gov/cybersecurity-advisories/all.xml"),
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
    ("Schneier on Security", "https://www.schneier.com/feed/atom/"),
    ("Graham Cluley", "https://grahamcluley.com/feed/"),
    ("Talos Intelligence", "https://blog.talosintelligence.com/rss/"),
    ("Microsoft Security", "https://www.microsoft.com/en-us/security/blog/feed/"),
    ("Google Project Zero", "https://projectzero.google/feed.xml"),
    ("SANS ISC", "https://isc.sans.edu/rssfeed.xml"),
]

SEED_VIDEOS_TR = [
    {
        "id": "Za7CbWkS9WM",
        "lang": "tr",
        "channel": "Bebar Bilim",
        "title": "Kuantum Kıyameti: Kuantum Bilgisayar Bütün Şifreleri Kırdığında",
        "date": "13.12 00:00",
        "ts": 1797110400,
        "url": "https://youtu.be/Za7CbWkS9WM",
    },
    {
        "id": "Q3Q526CvRUg",
        "lang": "tr",
        "channel": "Bebar Bilim",
        "title": "Bu Hafta Dünya Değişti - Kriptografi ve Yapay Zeka",
        "date": "03.12 00:00",
        "ts": 1796246400,
        "url": "https://youtu.be/Q3Q526CvRUg",
    },
    {
        "id": "F1QNk9lABwI",
        "lang": "tr",
        "channel": "siberköprü",
        "title": "Şifre Kırma Sanatı | Kriptografi Nedir?",
        "date": "06.07 00:00",
        "ts": 1751750400,
        "url": "https://youtu.be/F1QNk9lABwI",
    },
]

SEED_VIDEOS_EN = [
    {
        "id": "inWWhr5tnEA",
        "lang": "en",
        "channel": "NetworkChuck",
        "title": "What is Networking? | Network Fundamentals",
        "date": "01.12 00:00",
        "ts": 1796073600,
        "url": "https://youtu.be/inWWhr5tnEA",
    },
]

# (Kanal Adı, Channel ID, dil, sıkı_siber_filtre)
YT_CHANNELS = [
    ("Bebar Bilim", "UCDTSUkdlbcgEU-IGH_mHgmw", "tr", True),
    ("Can Değer", "UCL1Rp1QrhuRhl-sjP5KYwhw", "tr", True),
    ("Computerphile", "UC9-y-6csu5WGm29I7JiwpnA", "en", True),
    ("NetworkChuck", "UC9x0AN7BWHpCDHSm9NiJFJQ", "en", True),
    ("David Bombal", "UCP7WmQ_U4GB3K51Od9QvM0w", "en", True),
    ("John Hammond", "UCVeW9qkBjo3zosnqUbG7CFw", "en", True),
    ("LiveOverflow", "UClcE-kVhqyiHCcjYwcpfj9w", "en", True),
]

CYBER_POSITIVE = {
    "siber": 3, "güvenlik": 2, "guvenlik": 2, "zafiyet": 4, "fidye": 4,
    "veri ihlali": 5, "sızıntı": 3, "hacker": 4, "korsan": 3, "kimlik avı": 4,
    "phishing": 4, "malware": 4, "ransomware": 5, "exploit": 5, "cve": 5,
    "ddos": 4, "zero-day": 5, "0-day": 5, "sıfır gün": 5, "yama": 3, "patch": 3,
    "botnet": 4, "trojan": 4, "spyware": 4, "casus yazılım": 4, "advisory": 4,
    "apt": 4, "soc": 3, "siem": 3, "edr": 3, "firewall": 3, "kimlik": 2,
    "şifre": 2, "2fa": 3, "mfa": 3, "usom": 5, "cisa": 5, "kvkk": 4,
    "kriptografi": 4, "cryptography": 4, "saldırı": 3, "tehdit": 3, "casusluk": 4,
    "şifreleme": 3, "encryption": 3, "vulnerability": 4, "ctf": 4, "osint": 4,
    "dns": 3, "clickfix": 4, "linux": 3, "infostealer": 4, "backdoor": 4,
}

BLOCK_KEYWORDS = (
    "hyundai", "skoda", "euro ncap", "ncap", "otomobil", "araba", "suv", "sedan",
    "gta 6", "gta6", "oyun", "gameplay", "fragman", "trailer", "starship", "roket",
    "futbol", "maç", "transfer", "dizi", "film", "magazin", "indirim", "kampanya",
    "iphone", "galaxy", "pura 100", "kamera", "batarya", "şarj", "kulaklık",
    "suyun kaynağı", "muharrem", "anime", "shorts", "#shorts", "niye gpt",
)

VIDEO_STRONG_KEYWORDS = (
    "siber", "cyber", "güvenlik", "security", "hack", "hacker", "zafiyet",
    "vulnerability", "cve", "ransomware", "fidye", "şifreleme", "encryption",
    "kriptografi", "cryptography", "rsa", "tls", "vpn", "firewall", "malware",
    "phishing", "zero-day", "0-day", "quantum", "kuantum", "ctf", "osint",
    "exploit", "backdoor", "clickfix", "dns", "soc", "siem", "edr", "pentest",
    "reverse engineering", "tersine mühendislik", "şifre kırma",
)

TAGS = [
    ("Zero-Day / CVE", ("zero-day", "0-day", "sıfır gün", "cve-", "zafiyet", "vulnerability", "patch", "yama")),
    ("Ransomware", ("ransomware", "fidye", "lockbit", "clop")),
    ("Veri İhlali", ("breach", "leak", "veri ihlali", "exposed", "records", "sızıntı", "kvkk")),
    ("Phishing / IAM", ("phishing", "kimlik avı", "credential", "mfa", "sso", "oauth", "clickfix")),
    ("Malware / APT", ("malware", "trojan", "spyware", "botnet", "apt", "rat", "stealer", "backdoor")),
    ("Advisory", ("advisory", "cisa", "usom", "alert", "uyarı", "bildirim")),
]

UA = "CyberWeerBot/7.0 (+https://github.com/emirhangungoroglu/CyberWeer)"


def clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def norm_key(title: str) -> str:
    return re.sub(r"[^a-z0-9çğıöşü]+", "", (title or "").lower())


def detect_tag(text: str, default_tag: str) -> str:
    low = text.lower()
    for label, keys in TAGS:
        if any(k in low for k in keys):
            return label
    return default_tag


def cyber_score(text: str) -> int:
    low = text.lower()
    if any(bad in low for bad in BLOCK_KEYWORDS):
        if not re.search(r"\bcve-\d{4}-\d+\b|ransomware|advisory|usom|zero-day|0-day", low):
            return -100
    score = 0
    for kw, pts in CYBER_POSITIVE.items():
        if re.search(r"\b" + re.escape(kw) + r"\b", low):
            score += pts
    return score


def is_relevant_video(title: str, summary: str, tags_text: str, url: str) -> bool:
    if "/shorts/" in (url or "").lower():
        return False
    hay = f"{title} {summary} {tags_text}".lower()
    if any(bad in hay for bad in BLOCK_KEYWORDS):
        return False
    return any(k in hay for k in VIDEO_STRONG_KEYWORDS)


def is_clean_cyber_item(item: dict, cutoff_ts: int) -> bool:
    ts = item.get("ts", 0)
    if not isinstance(ts, (int, float)) or ts < cutoff_ts:
        return False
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


def fetch_bytes(url: str) -> bytes | None:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "application/rss+xml, application/xml, text/xml, text/html;q=0.9, */*;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.read()
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        print(f"[WARN] {url}: {e}")
        return None


def local(tag: str) -> str:
    return tag.split("}", 1)[-1].lower()


def parse_feed(xml_bytes: bytes, source: str, tz: ZoneInfo, default_tag: str, min_score: int, cutoff_ts: int) -> list[dict]:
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
        categories = []
        for ch in el:
            n = local(ch.tag)
            txt = "".join(ch.itertext()).strip()
            if n == "title" and not title:
                title = clean(txt)
            elif n in ("description", "summary") and not summary:
                summary = clean(txt)
            elif n == "source" and not publisher:
                publisher = clean(txt)
            elif n == "category" and txt:
                categories.append(clean(txt))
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
        dt = parse_dt(pub, tz)
        ts = int(dt.timestamp())
        if ts < cutoff_ts:
            continue
        src_label = publisher if (source == "Google Haberler TR" and publisher) else source
        hay = f"{title} {summary} {' '.join(categories)}"
        score = cyber_score(hay)
        if score < min_score:
            continue
        out.append({
            "source": src_label,
            "tag": detect_tag(hay, default_tag),
            "date": dt.strftime("%d.%m %H:%M"),
            "ts": ts,
            "title": title,
            "url": link,
            "_score": score,
        })
    return out


def fetch_mynet_cyber(tz: ZoneInfo, cutoff_ts: int) -> list[dict]:
    raw = fetch_bytes(MYNET_CYBER_URL)
    if not raw:
        return []
    text = raw.decode("utf-8", errors="ignore")
    out, seen = [], set()
    now_dt = datetime.datetime.now(tz)
    for m in re.finditer(r'href="(https://www\.mynet\.com/haber/[^"#?]+)"[^>]*>([^<]{18,160})</a>', text):
        url, title = m.group(1).strip(), clean(m.group(2))
        if url in seen:
            continue
        seen.add(url)
        score = cyber_score(title)
        if score < 3:
            continue
        out.append({
            "source": "Mynet",
            "tag": detect_tag(title, "Siber Güvenlik"),
            "date": now_dt.strftime("%d.%m %H:%M"),
            "ts": int(now_dt.timestamp()),
            "title": title,
            "url": url,
            "_score": score,
        })
    return out[:6]


def interleave_by_source(buckets: list[list[dict]], limit: int, max_per_source: int = 8) -> list[dict]:
    """Tek bir kaynağın (ör. Mynet) akışın tamamını doldurmasını engeller."""
    queues = [list(b) for b in buckets if b]
    counts: dict[str, int] = {}
    seen: set[str] = set()
    result: list[dict] = []

    progressed = True
    while len(result) < limit and progressed:
        progressed = False
        for q in queues:
            while q:
                it = q.pop(0)
                src = it.get("source", "")
                key = norm_key(it.get("title", ""))
                if not key or key in seen:
                    continue
                if counts.get(src, 0) >= max_per_source:
                    continue
                seen.add(key)
                counts[src] = counts.get(src, 0) + 1
                result.append(it)
                progressed = True
                break
            if len(result) >= limit:
                break

    # Kota nedeniyle yer kaldıysa kalan yüksek puanlı kayıtlarla tamamla
    if len(result) < limit:
        leftovers = [it for q in queues for it in q]
        leftovers.sort(key=lambda x: (x.get("ts", 0), x.get("_score", 0)), reverse=True)
        for it in leftovers:
            key = norm_key(it.get("title", ""))
            if not key or key in seen:
                continue
            seen.add(key)
            result.append(it)
            if len(result) >= limit:
                break

    for it in result:
        it.pop("_score", None)
    return result


def collect(
    feeds: list[tuple[str, str]],
    tz: ZoneInfo,
    default_tag: str,
    min_score: int,
    cutoff_ts: int,
    extra_items: list[dict] | None = None,
    limit: int = 100,
    per_source_limit: int = 12,
    max_per_source: int = 10,
) -> tuple[list[dict], dict[str, int]]:
    buckets: list[list[dict]] = []
    stats: dict[str, int] = {}

    for src, url in feeds:
        raw = fetch_bytes(url)
        if not raw:
            stats[src] = stats.get(src, 0)
            continue
        items = parse_feed(raw, src, tz, default_tag, min_score, cutoff_ts)
        items.sort(key=lambda x: (x["ts"], x["_score"]), reverse=True)
        sliced = items[:per_source_limit]
        stats[src] = stats.get(src, 0) + len(sliced)
        buckets.append(sliced)

    if extra_items:
        buckets.append(extra_items)
        stats["Mynet"] = len(extra_items)

    merged = interleave_by_source(buckets, limit=limit, max_per_source=max_per_source)
    return merged, stats


def collect_videos(tz: ZoneInfo, cutoff_ts: int) -> dict:
    tr_map: dict[str, dict] = {v["id"]: dict(v) for v in SEED_VIDEOS_TR}
    en_map: dict[str, dict] = {v["id"]: dict(v) for v in SEED_VIDEOS_EN}

    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "yt": "http://www.youtube.com/xml/schemas/2015",
        "media": "http://search.yahoo.com/mrss/",
    }
    kept_counts = {"tr": 0, "en": 0}
    dropped_counts = {"tr": 0, "en": 0}

    for channel_name, channel_id, lang, strict_filter in YT_CHANNELS:
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
        raw = fetch_bytes(url)
        if not raw:
            continue
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            continue
        target = tr_map if lang == "tr" else en_map
        for entry in root.findall("atom:entry", ns):
            vid = entry.findtext("yt:videoId", default="", namespaces=ns).strip()
            title = clean(entry.findtext("atom:title", default="", namespaces=ns))
            pub = entry.findtext("atom:published", default="", namespaces=ns)
            link_el = entry.find("atom:link", ns)
            vurl = (link_el.attrib.get("href") if link_el is not None else "") or f"https://www.youtube.com/watch?v={vid}"
            desc = ""
            keywords = []
            group = entry.find("media:group", ns)
            if group is not None:
                desc = clean(group.findtext("media:description", default="", namespaces=ns))
                kw_text = group.findtext("media:keywords", default="", namespaces=ns)
                if kw_text:
                    keywords.append(clean(kw_text))
            for cat in entry.findall("atom:category", ns):
                term = (cat.attrib.get("term") or cat.attrib.get("label") or "").strip()
                if term:
                    keywords.append(term)
            tags_text = " ".join(keywords)
            if not vid or not title:
                continue
            if strict_filter and not is_relevant_video(title, desc, tags_text, vurl):
                dropped_counts[lang] += 1
                continue
            dt = parse_dt(pub, tz)
            ts = int(dt.timestamp())
            target[vid] = {
                "id": vid,
                "lang": lang,
                "channel": channel_name,
                "title": title,
                "date": dt.strftime("%d.%m %H:%M"),
                "ts": ts,
                "url": f"https://youtu.be/{vid}",
            }
            kept_counts[lang] += 1

    def trim_lang(mapping: dict[str, dict], seeds: list[dict]) -> list[dict]:
        seed_ids = {s["id"] for s in seeds}
        fresh = [v for v in mapping.values() if v["id"] in seed_ids or v.get("ts", 0) >= cutoff_ts]
        fresh.sort(key=lambda x: x.get("ts", 0), reverse=True)
        return fresh[:MAX_VIDEOS_PER_LANG]

    tr_list = trim_lang(tr_map, SEED_VIDEOS_TR)
    en_list = trim_lang(en_map, SEED_VIDEOS_EN)
    all_list = sorted(tr_list + en_list, key=lambda x: x.get("ts", 0), reverse=True)
    return {
        "tr": tr_list,
        "en": en_list,
        "items": all_list,
        "stats": {"kept": kept_counts, "dropped": dropped_counts},
    }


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


def write_json_atomic(path: str, payload: dict) -> None:
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def main() -> None:
    tz = ZoneInfo("Europe/Istanbul")
    now_dt = datetime.datetime.now(tz)
    now = now_dt.strftime("%d.%m.%Y %H:%M")
    cutoff_ts = int((now_dt - datetime.timedelta(days=MAX_AGE_DAYS)).timestamp())

    os.makedirs("data", exist_ok=True)
    news_path = os.path.join("data", "news.json")
    prev_news = load_existing(news_path, {"updated_at": "", "tr": [], "en": []})

    prev_tr = [x for x in prev_news.get("tr", []) if is_clean_cyber_item(x, cutoff_ts)]
    prev_en = [x for x in prev_news.get("en", []) if is_clean_cyber_item(x, cutoff_ts)]

    mynet_tr = fetch_mynet_cyber(tz, cutoff_ts)
    tr, tr_stats = collect(
        TR_FEEDS, tz, "Siber Güvenlik", min_score=3, cutoff_ts=cutoff_ts,
        extra_items=mynet_tr, limit=100, per_source_limit=14, max_per_source=12
    )
    en, en_stats = collect(
        EN_FEEDS, tz, "Threat Intel", min_score=3, cutoff_ts=cutoff_ts,
        limit=140, per_source_limit=14, max_per_source=14
    )

    payload = {
        "updated_at": now if (tr or en) else prev_news.get("updated_at", ""),
        "tr": tr if tr else prev_tr,
        "en": en if en else prev_en,
        "stats": {"tr": tr_stats, "en": en_stats},
    }
    write_json_atomic(news_path, payload)

    videos_path = os.path.join("data", "videos.json")
    vdata = collect_videos(tz, cutoff_ts)
    v_payload = {
        "updated_at": now,
        "tr": vdata["tr"],
        "en": vdata["en"],
        "items": vdata["items"],
        "stats": vdata["stats"],
    }
    write_json_atomic(videos_path, v_payload)

    print(
        f"[OK] TR={len(payload['tr'])} EN={len(payload['en'])} "
        f"VID_TR={len(vdata['tr'])} VID_EN={len(vdata['en'])} "
        f"DROP_VID={vdata['stats']['dropped']}"
    )


if __name__ == "__main__":
    main()
