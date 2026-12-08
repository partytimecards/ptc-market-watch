#!/usr/bin/env python3
"""Build a small, curated three-headline Pokémon TCG news feed from public RSS feeds."""
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

FEEDS = [
    ("PokéBeach", "https://www.pokebeach.com/feed"),
    ("PokéGuardian", "https://www.pokeguardian.com/feed"),
]
INCLUDE = re.compile(r"pokemon|pok[eé]mon|\btc[g]?\b|trading card|booster|trainer|collector|grading|psa|cgc|card game", re.I)
EXCLUDE = re.compile(r"pokemon go|pokemon unite|anime|manga|video game|pok[eé]mon sleep|pok[eé]mon masters", re.I)
OUT = Path("data/news.json")

def text_of(node, names):
    for name in names:
        found = node.find(name)
        if found is not None and found.text:
            return " ".join(found.text.split())
    return ""

def parse_date(value):
    if not value:
        return ""
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except Exception:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc).isoformat()
        except Exception:
            return ""

def read_feed(source, url):
    req = urllib.request.Request(url, headers={"User-Agent": "PTC-Market-Watch/1.0 (+https://partytimecards.github.io/ptc-market-watch/)"})
    with urllib.request.urlopen(req, timeout=20) as response:
        root = ET.fromstring(response.read())
    entries = root.findall(".//item")
    if not entries:
        ns = {"a": "http://www.w3.org/2005/Atom"}
        entries = root.findall(".//a:entry", ns)
    results = []
    for item in entries:
        title = text_of(item, ["title", "{http://www.w3.org/2005/Atom}title"])
        link = text_of(item, ["link"])
        if not link:
            atom_link = item.find("{http://www.w3.org/2005/Atom}link")
            if atom_link is not None:
                link = atom_link.attrib.get("href", "")
        date = text_of(item, ["pubDate", "published", "updated", "{http://www.w3.org/2005/Atom}published", "{http://www.w3.org/2005/Atom}updated"])
        if not title or not link or not INCLUDE.search(title) or EXCLUDE.search(title):
            continue
        low = title.lower()
        category = "MARKET" if re.search(r"price|market|grading|psa|cgc|auction|value|sales", low) else "RELEASES" if re.search(r"revealed|announced|release|collection|booster|tin|set", low) else "HOBBY"
        results.append({"title": title, "url": link, "source": source, "published": parse_date(date), "category": category})
    return results

def main():
    items = []
    for source, url in FEEDS:
        try:
            items.extend(read_feed(source, url))
        except Exception as exc:
            print(f"Feed unavailable ({source}): {exc}")
    unique = {}
    for item in items:
        unique[item["url"]] = item
    items = list(unique.values())
    items.sort(key=lambda x: x["published"], reverse=True)
    chosen = []
    for item in items:
        if any(x["title"].lower() == item["title"].lower() for x in chosen):
            continue
        chosen.append(item)
        if len(chosen) == 3:
            break
    if not chosen and OUT.exists():
        print("No feed entries retrieved; keeping the previous news file.")
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"updated_at": datetime.now(timezone.utc).isoformat(), "headlines": chosen}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(chosen)} headlines to {OUT}")

if __name__ == "__main__":
    main()
