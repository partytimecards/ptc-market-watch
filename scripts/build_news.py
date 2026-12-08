#!/usr/bin/env python3
"""Build a compact three-headline Pokémon TCG feed from publisher news pages."""
import json
import re
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

SOURCES = [
    ("PokéBeach", "https://www.pokebeach.com/category/news/tcg"),
    ("PokéGuardian", "https://www.pokeguardian.com/"),
]
OUT = Path("data/news.json")
TITLE_HINT = re.compile(r"pokemon|pok[eé]mon|\btc[g]?\b|card|booster|trainer|collector|grading|psa|cgc|tin|set|revealed|announced|price|market|auction|release|collection", re.I)
SKIP = re.compile(r"^(home|about|contact|forums?|news|guides|podcast|shop|login|register|read more|view all|next|previous)$", re.I)

class LinkParser(HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.current = None
        self.links = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and attrs.get("href"):
            self.current = {"url": urljoin(self.base, attrs["href"]), "parts": []}
    def handle_data(self, data):
        if self.current is not None:
            self.current["parts"].append(data)
    def handle_endtag(self, tag):
        if tag == "a" and self.current is not None:
            title = " ".join(" ".join(self.current["parts"]).split())
            url = self.current["url"]
            host = urlparse(url).netloc.lower()
            if title and len(title) >= 22 and not SKIP.match(title) and host in ("www.pokebeach.com", "pokebeach.com", "www.pokeguardian.com", "pokeguardian.com"):
                self.links.append({"title": title, "url": url})
            self.current = None

def fetch_page(source, url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; PTC-Market-Watch/1.0; +https://partytimecards.github.io/ptc-market-watch/)"})
    with urllib.request.urlopen(request, timeout=25) as response:
        html = response.read().decode("utf-8", errors="replace")
    parser = LinkParser(url)
    parser.feed(html)
    results = []
    seen = set()
    for link in parser.links:
        title, href = link["title"], link["url"]
        path = urlparse(href).path.rstrip("/")
        if not path or path in ("/category/news/tcg", "/"):
            continue
        if source == "PokéBeach" and not TITLE_HINT.search(title):
            continue
        if href in seen:
            continue
        seen.add(href)
        low = title.lower()
        category = "MARKET" if re.search(r"price|market|grading|psa|cgc|auction|value|sales", low) else "RELEASES" if re.search(r"revealed|announced|release|collection|booster|tin|set", low) else "HOBBY"
        results.append({"title": title, "url": href, "source": source, "published": "", "category": category})
    return results

def main():
    items = []
    for source, url in SOURCES:
        try:
            found = fetch_page(source, url)
            print(f"{source}: found {len(found)} candidate headlines")
            items.extend(found)
        except Exception as exc:
            print(f"Source unavailable ({source}): {exc}")
    unique = {}
    for item in items:
        unique[item["url"]] = item
    items = list(unique.values())
    chosen = []
    # Lead with one headline from each publisher, then fill remaining slots by feed order.
    for source in ("PokéBeach", "PokéGuardian"):
        item = next((x for x in items if x["source"] == source), None)
        if item and not any(x["url"] == item["url"] for x in chosen):
            chosen.append(item)
    for item in items:
        if any(x["url"] == item["url"] or x["title"].lower() == item["title"].lower() for x in chosen):
            continue
        chosen.append(item)
        if len(chosen) == 3:
            break
    if not chosen:
        if OUT.exists():
            print("No headlines retrieved; keeping the previous news file.")
            return
        raise RuntimeError("No headlines retrieved from either publisher.")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"updated_at": datetime.now(timezone.utc).isoformat(), "headlines": chosen}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(chosen)} headlines to {OUT}")

if __name__ == "__main__":
    main()
