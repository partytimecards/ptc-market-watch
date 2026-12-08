#!/usr/bin/env python3
"""Build a compact, market-first Pokémon TCG headline feed."""
import json
import re
import time
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

SOURCES = [
    ("The Drove", "https://thedrovetcg.com/articles"),
    ("Trading Card Axis", "https://tradingcardaxis.com/pokemon/market-report/"),
    ("TickerMint", "https://tickermint.cards/press"),
    # Hobby news is a fallback only; market reporting always takes priority.
    ("PokéBeach", "https://www.pokebeach.com/category/news/tcg"),
]
OUT = Path("data/news.json")
MARKET_HINT = re.compile(r"market|price|mover|gainer|declin|sales|graded|grading|psa|cgc|auction|value|record high|index|worth", re.I)
SKIP = re.compile(r"^(home|about|contact|forums?|news|guides|podcast|shop|login|register|read more|view all|next|previous)$", re.I)

class PageParser(HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.current = None
        self.links = []
        self.text = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and attrs.get("href"):
            self.current = {"url": urljoin(self.base, attrs["href"]), "parts": []}
    def handle_data(self, data):
        cleaned = " ".join(data.split())
        if cleaned:
            self.text.append(cleaned)
            if self.current is not None:
                self.current["parts"].append(cleaned)
    def handle_endtag(self, tag):
        if tag == "a" and self.current is not None:
            title = " ".join(self.current["parts"]).strip()
            url = self.current["url"]
            if title and len(title) >= 18 and not SKIP.match(title):
                self.links.append({"title": title, "url": url})
            self.current = None

def fetch_page(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; PTC-Market-Watch/1.0; +https://partytimecards.github.io/ptc-market-watch/)"})
    last_error = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=25) as response:
                html = response.read().decode("utf-8", errors="replace")
            parser = PageParser(url)
            parser.feed(html)
            return parser
        except Exception as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(3 * (attempt + 1))
    raise last_error

def article_item(source, title, url):
    return {"title": title, "url": url, "source": source, "published": "", "category": "MARKET"}

def collect_drove(parser):
    items = []
    for link in parser.links:
        title = link["title"]
        if urlparse(link["url"]).netloc not in ("thedrovetcg.com", "www.thedrovetcg.com"):
            continue
        if MARKET_HINT.search(title) and re.search(r"/(articles|article|blog)/", urlparse(link["url"]).path):
            if "The Drove Weekly" in title:
                title = "The Drove Weekly: this week's biggest Pokémon card price movers"
            items.append(article_item("The Drove", title, link["url"]))
    return items

def collect_axis(parser):
    items = []
    for link in parser.links:
        title = link["title"]
        if "tradingcardaxis.com" not in urlparse(link["url"]).netloc:
            continue
        if "Poke Pulse" in title and "Market Report" in title:
            items.append(article_item("Trading Card Axis", title, link["url"]))
    return items[:1]

def collect_tickermint(parser):
    text = " ".join(parser.text)
    items = []
    singles = re.search(
        r"Pokemon single cards worth \$5 or more had a median price change of ([^:]+):\s*([\d.]+)%? rose and ([\d.]+)%? fell, across ([\d,]+) cards",
        text, re.I
    )
    if singles:
        change, rose, fell, count = singles.groups()
        title = f"Pokémon singles $5+ had a median move of {change.strip()}; {rose}% rose and {fell}% fell across {count} cards"
        items.append(article_item("TickerMint", title, "https://tickermint.cards/press"))
    gainer = re.search(
        r"biggest Pokemon gainer in the week to ([A-Za-z0-9 ,]+) was (.*?) from (.*?) \((.*?)\), up ([\d.]+)% from",
        text, re.I
    )
    if gainer:
        _, card, set_name, finish, move = gainer.groups()
        title = f"Biggest weekly Pokémon card gainer: {card.strip()} from {set_name.strip()} rose {move}%"
        items.append(article_item("TickerMint", title, "https://tickermint.cards/press"))
    return items[:1]

def collect_pokebeach(parser):
    items = []
    for link in parser.links:
        title, url = link["title"], link["url"]
        host = urlparse(url).netloc.lower()
        if host not in ("www.pokebeach.com", "pokebeach.com"):
            continue
        if MARKET_HINT.search(title) and urlparse(url).path not in ("", "/category/news/tcg"):
            items.append(article_item("PokéBeach", title, url))
    return items

def main():
    collected = []
    collectors = {
        "The Drove": collect_drove,
        "Trading Card Axis": collect_axis,
        "TickerMint": collect_tickermint,
        "PokéBeach": collect_pokebeach,
    }
    for source, url in SOURCES:
        try:
            parser = fetch_page(url)
            found = collectors[source](parser)
            print(f"{source}: found {len(found)} market-relevant headlines")
            collected.extend(found)
        except Exception as exc:
            print(f"Source unavailable ({source}): {exc}")

    unique = {}
    for item in collected:
        unique.setdefault(item["url"] + "|" + item["title"], item)
    items = list(unique.values())

    # Prefer one headline per market-focused publisher, then fill any gaps.
    chosen = []
    for source in ("TickerMint", "Trading Card Axis", "The Drove", "PokéBeach"):
        item = next((x for x in items if x["source"] == source), None)
        if item and item not in chosen:
            chosen.append(item)
        if len(chosen) == 3:
            break
    for item in items:
        if item not in chosen:
            chosen.append(item)
        if len(chosen) == 3:
            break

    # If a publisher is temporarily unavailable, retain its previous market headline
    # rather than shrinking the strip or replacing it with unrelated hobby news.
    if OUT.exists() and len(chosen) < 3:
        try:
            previous = json.loads(OUT.read_text(encoding="utf-8")).get("headlines", [])
            for item in previous:
                if item.get("category") == "MARKET" and item.get("url") not in {x.get("url") for x in chosen}:
                    chosen.append(item)
                if len(chosen) == 3:
                    break
        except (OSError, ValueError, TypeError):
            pass

    if not chosen:
        if OUT.exists():
            print("No headlines retrieved; keeping the previous news file.")
            return
        raise RuntimeError("No market headlines retrieved from any source.")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"updated_at": datetime.now(timezone.utc).isoformat(), "headlines": chosen}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(chosen)} market-first headlines to {OUT}")

if __name__ == "__main__":
    main()
