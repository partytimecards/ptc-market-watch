import json, re, urllib.request
from pathlib import Path
from datetime import datetime, timezone, timedelta

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
HIST = DATA / "history"
BASE = "https://tcgcsv.com/tcgplayer/3"

# Keep actual English expansions and standalone special expansions.
# Remove promos, subsets, decks, kits, accessories, and boxed products
# that TCGCSV lists as separate catalog groups.
EXCLUDE_EXACT = {
    "Alternate Art Promos", "Best of Promos", "Blister Exclusives",
    "Burger King Promos", "Countdown Calendar Promos", "Deck Exclusives",
    "First Partner Collection 2026", "First Partner Pack", "Jumbo Cards",
    "League & Championship Cards", "McDonald's 25th Anniversary Promos",
    "McDonald's Promos 2011", "McDonald's Promos 2012", "McDonald's Promos 2014",
    "McDonald's Promos 2015", "McDonald's Promos 2016", "McDonald's Promos 2017",
    "McDonald's Promos 2018", "McDonald's Promos 2019", "McDonald's Promos 2022",
    "McDonald's Promos 2023", "McDonald's Promos 2024", "McDonald's Promos 2026",
    "Miscellaneous Cards & Products", "My First Battle",
    "Pikachu World Collection Promos", "Prize Pack Series Cards",
    "Southeast Asia Exclusives", "Trading Card Game Classic",
    "World Championship Decks", "WoTC Promo",
}
EXCLUDE_PATTERNS = (
    r"\bpromos?\b", r"\btrainer kit\b", r"\btrainer gallery\b",
    r"\bradiant collection\b", r"\bshiny vault\b",
    r"\bgalarian gallery\b", r"\bclassic collection\b",
    r"\benergies\b", r"\btrainer deck\b", r"\bbattle academy\b",
    r"\bbattle stadium\b", r"\bcalendar\b",
)

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "PTC-Market-Watch/1.0"})
    with urllib.request.urlopen(req, timeout=45) as response:
        payload = json.loads(response.read())
    return payload.get("results", payload.get("data", [])) if isinstance(payload, dict) else payload

def num(value):
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None

def is_main_expansion(name):
    if name in EXCLUDE_EXACT:
        return False
    return not any(re.search(pattern, name, re.I) for pattern in EXCLUDE_PATTERNS)

def era(name):
    s = name.lower()
    groups = [
        ("Mega Evolution", ["me01:", "me02:", "me03:", "me04:", "me05:", "me06:", "me07:", "me: mega evolution", "me: ascended heroes", "me: 30th celebration"]),
        ("Scarlet & Violet", ["sv01:", "sv02:", "sv03:", "sv04:", "sv05:", "sv06:", "sv07:", "sv08:", "sv09:", "sv10:", "sv: black bolt", "sv: white flare", "sv: paldean fates", "sv: prismatic evolutions", "sv: scarlet & violet 151", "sv: shrouded fable", "scarlet & violet"]),
        ("Sword & Shield", ["swsh", "sword & shield", "champion's path", "darkness ablaze", "vivid voltage", "battle styles", "chilling reign", "evolving skies", "celebrations", "fusion strike", "brilliant stars", "astral radiance", "pokemon go", "lost origin", "silver tempest", "crown zenith", "hidden fates", "shining fates"]),
        ("Sun & Moon", ["sm -", "sm base", "sun & moon", "guardians rising", "burning shadows", "shining legends", "crimson invasion", "ultra prism", "forbidden light", "celestial storm", "dragon majesty", "lost thunder", "team up", "unbroken bonds", "unified minds", "cosmic eclipse"]),
        ("XY", ["xy -", "xy base", "xy", "flashfire", "furious fists", "phantom forces", "primal clash", "roaring skies", "ancient origins", "breakthrough", "breakpoint", "generations", "fates collide", "steam siege", "evolutions"]),
        ("Black & White", ["black and white", "black & white", "emerging powers", "noble victories", "next destinies", "dark explorers", "dragons exalted", "boundaries crossed", "plasma storm", "plasma freeze", "plasma blast", "legendary treasures"]),
        ("Diamond & Pearl / Platinum", ["diamond and pearl", "great encounters", "majestic dawn", "legends awakened", "mysterious treasures", "secret wonders", "rising rivals", "supreme victors", "platinum", "stormfront"]),
        ("HeartGold & SoulSilver", ["heartgold soulsilver", "undaunted", "unleashed", "triumphant", "call of legends"]),
        ("EX", ["ex ruby", "ex sandstorm", "ex dragon", "team magma", "team aqua", "hidden legends", "firered", "leafgreen", "team rocket returns", "deoxys", "emerald", "unseen forces", "delta species", "legend maker", "holon phantoms", "crystal guardians", "dragon frontiers", "power keepers"]),
        ("Wizards / Classic", ["base set", "jungle", "fossil", "team rocket", "gym heroes", "gym challenge", "neo genesis", "neo discovery", "neo revelation", "neo destiny", "expedition", "aquapolis", "skyridge", "legendary collection", "southern islands", "pop series", "rumble"]),
    ]
    for label, terms in groups:
        if any(term in s for term in terms):
            return label
    return "Other / Special Sets"

def pct_change(current, previous):
    if previous <= 0:
        return None
    return round((current / previous - 1) * 100, 2)

def date_of(snapshot):
    return datetime.fromisoformat(snapshot["as_of"]).date()

def main():
    HIST.mkdir(parents=True, exist_ok=True)
    today = datetime.now(timezone.utc).date().isoformat()
    sets = []

    for group in fetch(BASE + "/groups"):
        group_id = group.get("groupId")
        name = group.get("name", "")
        if group_id is None or not name or not is_main_expansion(name):
            continue
        try:
            products = fetch(f"{BASE}/{group_id}/products")
            prices = fetch(f"{BASE}/{group_id}/prices")
        except Exception as error:
            print("skip", name, error)
            continue

        price_map = {}
        for price in prices:
            value = num(price.get("marketPrice")) or num(price.get("midPrice"))
            if value and value > 0:
                price_map.setdefault(price.get("productId"), {})[
                    str(price.get("subTypeName") or "Unknown")
                ] = value

        candidates = [
            product for product in products
            if not re.search(
                r"booster box|booster pack|elite trainer box|collection box|theme deck|starter deck|display|case|tin|playmat|sleeve|binder|figure",
                str(product.get("name") or ""), re.I
            )
        ]
        regular_total = 0.0
        master_total = 0.0
        priced_count = 0

        for product in candidates:
            variants = price_map.get(product.get("productId"), {})
            if not variants:
                continue
            # Prefer the standard non-foil printing; fall back only if absent.
            regular = next(
                (variants[key] for key in ("Normal", "Holofoil", "Reverse Holofoil") if key in variants),
                next(iter(variants.values()))
            )
            regular_total += regular
            master_total += sum(variants.values())
            priced_count += 1

        if candidates:
            sets.append({
                "id": group_id,
                "name": name,
                "era": era(name),
                "regular_value": round(regular_total, 2),
                "master_estimate": round(master_total, 2),
                "card_count": len(candidates),
                "priced_count": priced_count,
                "coverage": round(priced_count / len(candidates), 4),
                "change_7d": None,
                "change_30d": None,
                "change_90d": None,
                "note": "Main English expansion catalog group. Values are estimates from priced TCGCSV card entries; variant checklist is still provisional."
            })

    # Load prior daily snapshots and retain only today's approved expansion universe.
    allowed_ids = {item["id"] for item in sets}
    snapshots_by_date = {}
    for path in sorted(HIST.glob("*.json")):
        try:
            snapshot = json.loads(path.read_text())
            snapshot["sets"] = [x for x in snapshot.get("sets", []) if x.get("id") in allowed_ids]
            snapshots_by_date[snapshot["as_of"]] = snapshot
        except Exception as error:
            print("could not read snapshot", path, error)

    snapshots_by_date[today] = {"as_of": today, "sets": sets}
    snapshots = [snapshots_by_date[key] for key in sorted(snapshots_by_date)]

    # Per-set changes compare with the latest snapshot on or before each cutoff.
    for current in sets:
        for days, key in ((7, "change_7d"), (30, "change_30d"), (90, "change_90d")):
            cutoff = datetime.fromisoformat(today).date() - timedelta(days=days)
            prior = [snap for snap in snapshots if date_of(snap) <= cutoff]
            if prior:
                old = next((item for item in prior[-1]["sets"] if item["id"] == current["id"]), None)
                if old and old.get("regular_value"):
                    current[key] = pct_change(current["regular_value"], old["regular_value"])

    # Overall market movement is dollar-weighted: compare combined dollars for
    # the same expansions in both snapshots, not the simple average of set % moves.
    summary_changes = {}
    current_by_id = {item["id"]: item for item in sets}
    for days, key in ((7, "change_7d"), (30, "change_30d"), (90, "change_90d")):
        cutoff = datetime.fromisoformat(today).date() - timedelta(days=days)
        prior = [snap for snap in snapshots if date_of(snap) <= cutoff]
        if not prior:
            summary_changes[key] = None
            continue
        old_by_id = {item["id"]: item for item in prior[-1]["sets"]}
        shared = set(current_by_id) & set(old_by_id)
        old_total = sum(old_by_id[item_id]["regular_value"] for item_id in shared)
        new_total = sum(current_by_id[item_id]["regular_value"] for item_id in shared)
        summary_changes[key] = pct_change(new_total, old_total) if old_total else None

    # Market index is also dollar-weighted, with its first available point = 100.
    history = {}
    for label, days in (("7d", 7), ("30d", 30), ("90d", 90), ("365d", 365), ("all", None)):
        start = datetime.fromisoformat(today).date() - timedelta(days=days) if days else None
        chosen = [snap for snap in snapshots if start is None or date_of(snap) >= start]
        if len(chosen) < 2:
            history[label] = []
            continue
        base_values = {item["id"]: item["regular_value"] for item in chosen[0]["sets"] if item.get("regular_value")}
        points = []
        for snap in chosen:
            values = {item["id"]: item["regular_value"] for item in snap["sets"] if item.get("regular_value")}
            shared = set(base_values) & set(values)
            base_total = sum(base_values[item_id] for item_id in shared)
            current_total = sum(values[item_id] for item_id in shared)
            if base_total:
                points.append({"date": snap["as_of"], "index": round(current_total / base_total * 100, 2)})
        history[label] = points

    total_value = round(sum(item["regular_value"] for item in sets), 2)
    total_cards = sum(item["card_count"] for item in sets)
    priced_cards = sum(item["priced_count"] for item in sets)
    summary = {
        "regular_market_value": total_value,
        "change_7d": summary_changes["change_7d"],
        "change_30d": summary_changes["change_30d"],
        "change_90d": summary_changes["change_90d"],
        "set_count": len(sets),
        "card_count": total_cards,
        "priced_count": priced_cards,
        "coverage": round(priced_cards / total_cards, 4) if total_cards else None,
    }

    output = {
        "as_of": today,
        "summary": summary,
        "sets": sorted(sets, key=lambda item: item["name"].lower()),
        "history": history,
    }
    (DATA / "market.json").write_text(json.dumps(output, indent=2) + "\n")
    (HIST / f"{today}.json").write_text(json.dumps({"as_of": today, "sets": sets}, indent=2) + "\n")
    print("Updated", len(sets), "main English expansion groups on", today)
    print("Card price coverage:", priced_cards, "/", total_cards)
    print("30-day dollar-weighted market change:", summary_changes["change_30d"])

if __name__ == "__main__":
    main()
