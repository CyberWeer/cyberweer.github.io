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

TR_FEEDS = [
    ("Webtekno", "https://www.webtekno.com/rss.xml"),
    ("ShiftDelete", "https://shiftdelete.net/feed"),
    ("DonanımHaber", "https://www.donanimhaber.com/rss/tum/"),
]

EN_FEEDS = [
    ("The Hacker News", "https://feeds.feedburner.com/TheHackersNews"),
    ("BleepingComputer", "https://www.bleepingcomputer.com/feed/"),
    ("CISA", "https://www.cisa.gov/cybersecurity-advisories/all.xml"),
    ("Krebs on Security", "https://krebsonsecurity.com/feed/"),
]

TR_KEYWORDS = (
    "siber", "güvenlik", "guvenlik", "zafiyet", "fidye", "veri ihlali", "hacker",
    "kimlik avı", "phishing", "malware", "ransomware", "exploit", "cve", "ddos",
    "sızıntı", "casus", "yama", "zero-day",
)

TAGS = [
    ("Ransomware", ("ransomware", "fidye")),
    ("CVE / Zafiyet", ("cve-", "zafiyet", "vulnerability", "zero-day", "patch", "yama")),
    ("Veri İhlali", ("breach", "leak", "veri ihlali", "sızıntı", "exposed")),
    ("Phishing", ("phishing", "kimlik avı", "credential")),
    ("Malware", ("malware", "trojan", "spyware", "botnet", "casus", "rat")),
    ("Advisory", ("advisory", "cisa", "alert", "uyarı")),
]

UA = "CyberWeerBot/2.0 (+https://cyberweer.github.io)"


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


def fmt_date(raw: str, tz: ZoneInfo) -> str:
    if not raw:
        return datetime.datetime.now(tz).strftime("%d.%m %H:%M")
    s = raw.strip()
    for fn in (
        lambda x: datetime.datetime.fromisoformat(x.replace("Z", "+00:00")),
        parsedate_to_datetime,
    ):
        try:
            dt = fn(s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.timezone.utc)
            return dt.astimezone(tz).strftime("%d.%m %H:%M")
        except Exception:
            pass
    return s[:16]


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


def parse_feed(xml_bytes: bytes, source: str, tz: ZoneInfo, default_tag: str, require_cyber: bool) -> list[dict]:
    out = []
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as e:
        print(f"[WARN] XML {source}: {e}")
        return out

    for el in root.iter():
        if local(el.tag) not in ("item", "entry"):
            continue
        title = link = pub = summary = ""
        for ch in el:
            n = local(ch.tag)
            txt = "".join(ch.itertext()).strip()
            if n == "title" and not title:
                title = clean(txt)
            elif n in ("description", "summary") and not summary:
                summary = clean(txt)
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
        hay = f"{title} {summary}".lower()
        if require_cyber and not any(k in hay for k in TR_KEYWORDS):
            continue
        out.append({
            "source": source,
            "tag": detect_tag(hay, default_tag),
            "date": fmt_date(pub, tz),
            "title": title,
            "url": link,
        })
    return out


def collect(feeds: list[tuple[str, str]], tz: ZoneInfo, default_tag: str, require_cyber: bool, limit: int = 20) -> list[dict]:
    items, seen = [], set()
    for src, url in feeds:
        raw = fetch_xml(url)
        if not raw:
            continue
        for it in parse_feed(raw, src, tz, default_tag, require_cyber):
            key = re.sub(r"\W+", "", it["title"].lower())
            if key in seen:
                continue
            seen.add(key)
            items.append(it)
            if len(items) >= limit:
                return items
    return items


def main() -> None:
    tz = ZoneInfo("Europe/Istanbul")
    now = datetime.datetime.now(tz).strftime("%d.%m.%Y %H:%M")

    path = os.path.join("data", "news.json")
    prev = {"updated_at": "", "tr": [], "en": []}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    prev.update(loaded)
        except Exception:
            pass

    tr = collect(TR_FEEDS, tz, "Güvenlik", require_cyber=True)
    en = collect(EN_FEEDS, tz, "Threat Intel", require_cyber=False)

    payload = {
        "updated_at": now if (tr or en) else prev.get("updated_at", ""),
        "tr": tr if tr else prev.get("tr", []),
        "en": en if en else prev.get("en", []),
    }

    os.makedirs("data", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"[OK] TR={len(payload['tr'])} EN={len(payload['en'])}")


if __name__ == "__main__":
    main()
