import datetime
import html
import json
import os
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

TR_FEEDS = [
    ("Webtekno Güvenlik", "https://www.webtekno.com/rss.xml"),
    ("ShiftDelete", "https://shiftdelete.net/feed"),
    ("DonanımHaber", "https://www.donanimhaber.com/rss/tum/"),
]

EN_FEEDS = [
    ("The Hacker News", "https://feeds.feedburner.com/TheHackersNews"),
    ("BleepingComputer", "https://www.bleepingcomputer.com/feed/"),
    ("CISA Advisories", "https://www.cisa.gov/cybersecurity-advisories/all.xml"),
    ("Krebs on Security", "https://krebsonsecurity.com/feed/"),
]

CYBER_KEYWORDS = (
    "siber", "güvenlik", "guvenlik", "zafiyet", "fidye", "veri ihlali", "hacker",
    "kimlik avı", "phishing", "malware", "ransomware", "exploit", "cve", "ddos",
    "şifre", "sızıntı", "casus yazılım", "yaması", "firewall", "zero-day",
)

USER_AGENT = "CyberWeerBot/1.0 (+https://cyberweer.github.io)"
TIMEOUT_SECONDS = 15
MAX_PER_LANG = 18


def clean_html(raw: str) -> str:
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def shorten(text: str, limit: int = 210) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return (cut or text[:limit]).rstrip(".,;:") + "..."


def format_date(raw_date: str, tz: ZoneInfo) -> str:
    if not raw_date:
        return datetime.datetime.now(tz).strftime("%d.%m.%Y")
    raw = raw_date.strip()
    # ISO 8601 kontrolü (Atom / CISA)
    try:
        dt = datetime.datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt.astimezone(tz).strftime("%d.%m %H:%M")
    except ValueError:
        pass
    # RFC 2822 kontrolü (RSS pubDate)
    try:
        from email.utils import parsedate_to_datetime
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt.astimezone(tz).strftime("%d.%m %H:%M")
    except Exception:
        return raw[:16]


def fetch_xml(url: str) -> bytes | None:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            return resp.read()
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        print(f"[WARN] Fetch failed for {url}: {exc}")
        return None


def local_name(tag: str) -> str:
    return tag.split("}", 1)[-1].lower() if "}" in tag else tag.lower()


def extract_items(xml_bytes: bytes, source_name: str, tz: ZoneInfo, filter_tr_cyber: bool) -> list[dict]:
    items: list[dict] = []
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        print(f"[WARN] XML parse error for {source_name}: {exc}")
        return items

    entries = []
    for elem in root.iter():
        if local_name(elem.tag) in ("item", "entry"):
            entries.append(elem)

    for entry in entries:
        title = ""
        desc = ""
        link = ""
        pub_date = ""

        for child in entry:
            name = local_name(child.tag)
            text = "".join(child.itertext()).strip()
            if name == "title" and not title:
                title = clean_html(text)
            elif name in ("description", "summary", "encoded") and not desc:
                desc = clean_html(text)
            elif name == "link":
                href = (child.attrib.get("href") or "").strip()
                rel = (child.attrib.get("rel") or "alternate").strip()
                if href and rel in ("alternate", ""):
                    link = link or href
                elif text and not link:
                    link = text
            elif name in ("pubdate", "published", "updated") and not pub_date:
                pub_date = text

        if not title or not link:
            continue

        combined = f"{title} {desc}".lower()
        if filter_tr_cyber and not any(k in combined for k in CYBER_KEYWORDS):
            continue

        items.append({
            "source": source_name,
            "date": format_date(pub_date, tz),
            "title": title,
            "desc": shorten(desc or "Kaynak detayları için bağlantıyı açın.", 210),
            "url": link,
        })

    return items


def collect_lang(feeds: list[tuple[str, str]], tz: ZoneInfo, filter_tr_cyber: bool) -> list[dict]:
    results: list[dict] = []
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()

    for source_name, url in feeds:
        raw_xml = fetch_xml(url)
        if not raw_xml:
            continue
        parsed = extract_items(raw_xml, source_name, tz, filter_tr_cyber)
        for item in parsed:
            norm_url = item["url"].split("?")[0].rstrip("/").lower()
            norm_title = re.sub(r"\W+", "", item["title"].lower())
            if norm_url in seen_urls or norm_title in seen_titles:
                continue
            seen_urls.add(norm_url)
            seen_titles.add(norm_title)
            results.append(item)
            if len(results) >= MAX_PER_LANG:
                break
        if len(results) >= MAX_PER_LANG:
            break

    return results


def main() -> None:
    tz = ZoneInfo("Europe/Istanbul")
    now_str = datetime.datetime.now(tz).strftime("%d.%m.%Y %H:%M")

    tr_items = collect_lang(TR_FEEDS, tz, filter_tr_cyber=True)
    en_items = collect_lang(EN_FEEDS, tz, filter_tr_cyber=False)

    out_path = os.path.join("data", "news.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    # Mevcut dosyayı yedek/fallback olarak oku
    existing = {"updated_at": now_str, "tr": [], "en": []}
    if os.path.exists(out_path):
        try:
            with open(out_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    existing.update(loaded)
        except Exception:
            pass

    payload = {
        "updated_at": now_str,
        "tr": tr_items if tr_items else existing.get("tr", []),
        "en": en_items if en_items else existing.get("en", []),
    }

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"[OK] Saved {out_path} | TR: {len(payload['tr'])}, EN: {len(payload['en'])}, updated_at: {now_str}")


if __name__ == "__main__":
    main()
