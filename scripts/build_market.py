import json, re, urllib.request, unicodedata, time, urllib.parse
from pathlib import Path
from datetime import datetime, timezone, timedelta

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
HIST = DATA / "history"
BASE = "https://tcgcsv.com/tcgplayer/3"
TCGDEX = "https://api.tcgdex.net/v2/en"
SET_META = DATA / "set_metadata.json"

# Track English card sets, special releases, and card subsets.
# Sealed products and deck / kit catalog groups are deliberately excluded.
EXCLUDE_EXACT = {
    "Alternate Art Promos", "Best of Promos", "Blister Exclusives",
    "Burger King Promos", "Countdown Calendar Promos", "Deck Exclusives",
    "First Partner Collection 2026", "First Partner Pack", "Jumbo Cards",
    "League & Championship Cards", "McDonald's 25th Anniversary Promos",
    "McDonald's Promos 2011", "McDonald's Promos 2012", "McDonald's Promos 2014",
    "McDonald's Promos 2015", "McDonald's Promos 2016", "McDonald's Promos 2017",
    "McDonald's Promos 2018", "McDonald's Promos 2019", "McDonald's Promos 2022",
    "McDonald's Promos 2023", "McDonald's Promos 2024", "McDonald's Promos 2026",
    "Miscellaneous Cards & Products",
    "Pikachu World Collection Promos", "Prize Pack Series Cards",
    "Southeast Asia Exclusives", "WoTC Promo",
}
PRODUCT_SET_EXCLUDE_PATTERNS = (
    r"\btrainer kit\b", r"\bbattle academy\b", r"\bmy first battle\b",
    r"\bbattle stadium\b", r"\btrainer deck\b", r"\btheme deck\b",
    r"\bstarter deck\b", r"\bbattle deck\b", r"\bworld championship decks?\b",
    r"\be-reader sample cards?\b", r"\btrading card game classic\b",
    r"\benergies\b", r"\btrick or trade\b",
)
SUBSET_PATTERNS = (
    r"\btrainer gallery\b", r"\bgalarian gallery\b", r"\bshiny vault\b",
    r"\bradiant collection\b", r"\bclassic collection\b",
)
CARD_PRODUCT_EXCLUDE_RE = re.compile(
    r"\b(?:booster\s+(?:box|pack|bundle|display)|elite\s+trainer\s+box|"
    r"collection\s+box|premium\s+collection|tin(?:\s+case)?|"
    r"(?:single|3|two|2)[ -]?pack\s+blister|blister\s+pack|"
    r"deck\s+box|theme\s+deck|starter\s+deck|battle\s+deck|trainer\s+kit|"
    r"playmat|sleeves?|binder|portfolio|figure\s+collection|pin\s+collection|"
    r"product\s+case|case\s+of\s+\d+|sealed\s+product)\b",
    re.I,
)

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "PTC-Market-Watch/1.0"})
    with urllib.request.urlopen(req, timeout=45) as response:
        payload = json.loads(response.read())
    return payload.get("results", payload.get("data", [])) if isinstance(payload, dict) else payload

def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "PTC-Market-Watch/1.0"})
    with urllib.request.urlopen(req, timeout=45) as response:
        return json.loads(response.read())

def num(value):
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None

PROMO_PATTERNS = (
    r"\bpromos?\b", r"mcdonald", r"burger king", r"deck exclusives?",
    r"league & championship", r"prize pack", r"world championship",
    r"pikachu world collection", r"blister exclusives", r"first partner",
    r"jumbo cards", r"wotc promo",
)
SPECIAL_PATTERNS = (
    r"trainer gallery", r"galarian gallery", r"shiny vault",
    r"radiant collection", r"classic collection",
    r"pop series", r"\brumble\b", r"southern islands", r"dragon vault",
    r"double crisis", r"detective pikachu", r"\bgenerations\b",
    r"\bcelebrations\b", r"hidden fates", r"shining fates",
    r"champion.?s path", r"pokemon go", r"crown zenith", r"dragon majesty",
    r"trick or trade", r"kalos starter set",
)
def classify_group(name):
    if "miscellaneous cards" in name.lower():
        return None
    if any(re.search(p, name, re.I) for p in PRODUCT_SET_EXCLUDE_PATTERNS):
        return None
    if any(re.search(p, name, re.I) for p in PROMO_PATTERNS):
        return "promos"
    if name in EXCLUDE_EXACT:
        return None
    if any(re.search(p, name, re.I) for p in SPECIAL_PATTERNS):
        return "special"
    return "main"

def set_type_for_group(name, category):
    if any(re.search(p, name, re.I) for p in SUBSET_PATTERNS):
        return "Subset"
    return "Special Set" if category == "special" else "Expansion"

def is_single_card_product(product):
    """Accept individual card records only, not sealed/accessory catalog SKUs."""
    extended = {
        item.get("name"): item.get("value")
        for item in product.get("extendedData", [])
    }
    if not extended.get("Number") or not extended.get("Rarity"):
        return False
    return not CARD_PRODUCT_EXCLUDE_RE.search(str(product.get("name") or ""))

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

def normalize_set_name(value):
    value = re.sub(r"^[A-Z0-9]{2,8}:\s*", "", str(value or "")).strip()
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"\band\b", " ", value, flags=re.I)
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()

def set_name_aliases(name):
    clean = str(name or "").strip()
    if ":" in clean:
        prefix, remainder = clean.split(":", 1)
        if prefix.isalnum() and len(prefix) <= 8:
            clean = remainder.strip()

    normalized = normalize_set_name(name)
    exact_aliases = {
        "sm base set": ["Sun & Moon"],
        "xy base set": ["XY"],
        "expedition": ["Expedition Base Set"],
        "scarlet violet 151": ["151"],
    }
    if normalized in exact_aliases:
        return list(dict.fromkeys(normalize_set_name(x) for x in exact_aliases[normalized]))

    aliases = [clean]
    for prefix in ("SM - ", "SM ", "XY - ", "XY ", "EX ", "BW ", "DP "):
        if clean.lower().startswith(prefix.lower()):
            aliases.append(clean[len(prefix):].strip())
            break

    suffixes = (
        " Trainer Gallery", " Galarian Gallery", " Shiny Vault",
        " Classic Collection", " Radiant Collection", " Base Set",
    )
    for alias in list(aliases):
        for suffix in suffixes:
            if alias.lower().endswith(suffix.lower()):
                aliases.append(alias[:-len(suffix)].strip())

    aliases.extend({
        "Base Set (Shadowless)": ["Base Set"],
        "Rumble": ["Pokemon Rumble"],
    }.get(str(name or "").strip(), []))
    return list(dict.fromkeys(normalize_set_name(x) for x in aliases if x))

def tcgdex_metadata(groups):
    """Add release dates and series from TCGdex; cache by TCGCSV group ID."""
    try:
        cached = json.loads(SET_META.read_text()) if SET_META.exists() else {}
    except Exception:
        cached = {}
    try:
        briefs = fetch(TCGDEX + "/sets?sort:field=releaseDate&sort:order=ASC")
    except Exception as error:
        print("TCGdex set catalog unavailable; using cached dates:", error)
        return cached

    by_name = {}
    for order, item in enumerate(briefs):
        key = normalize_set_name(item.get("name"))
        if key:
            by_name[key] = {"id": item.get("id"), "name": item.get("name"), "release_order": order}

    updated = False
    for group in groups:
        gid, name = str(group.get("groupId")), group.get("name", "")
        prior = cached.get(gid, {})
        force_refresh = normalize_set_name(name) in {"sm base set", "xy base set"}
        if prior.get("release_date") and prior.get("series") and not force_refresh:
            continue
        match = next((by_name[a] for a in set_name_aliases(name) if a in by_name), None)
        if not match:
            continue
        meta = dict(match)
        try:
            detail = fetch_json(TCGDEX + "/sets/" + urllib.parse.quote(str(match["id"]), safe=""))
            meta["release_date"] = detail.get("releaseDate")
            series = detail.get("serie") or detail.get("series") or {}
            meta["series"] = series.get("name") if isinstance(series, dict) else str(series)
        except Exception as error:
            print("TCGdex detail unavailable for", name, error)
            meta.update({k: prior.get(k) for k in ("release_date", "series")})
        if meta.get("release_date") or meta.get("series"):
            cached[gid] = meta
            updated = True
        time.sleep(0.04)

    if updated or not SET_META.exists():
        SET_META.write_text(json.dumps(cached, indent=2) + "\n")
    return cached

def standard_variants(variants):
    """Exclude 1st Edition prices from standard set valuation when Unlimited exists."""
    standard = {k: v for k, v in variants.items() if "1st edition" not in k.lower()}
    return standard or variants

def standard_price(variants):
    eligible = standard_variants(variants)
    for key in ("Normal", "Unlimited", "Unlimited Holofoil", "Holofoil",
                "Unlimited Reverse Holofoil", "Reverse Holofoil"):
        if key in eligible:
            return eligible[key]
    return next(iter(eligible.values()), None)

def pct_change(current, previous):
    if previous <= 0:
        return None
    return round((current / previous - 1) * 100, 2)

def date_of(snapshot):
    return datetime.fromisoformat(snapshot["as_of"]).date()

def main():
    HIST.mkdir(parents=True, exist_ok=True)
    today = datetime.now(timezone.utc).date().isoformat()
    buckets = {"main": [], "special": [], "promos": []}
    seen_product_ids = set()
    all_groups = fetch(BASE + "/groups")
    set_metadata = tcgdex_metadata(all_groups)
    all_groups.sort(key=lambda g: {"main": 0, "special": 1, "promos": 2}.get(classify_group(g.get("name", "")), 9))

    for group in all_groups:
        group_id = group.get("groupId")
        name = group.get("name", "")
        category = classify_group(name)
        if group_id is None or not name or category is None:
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

        candidates = [product for product in products if is_single_card_product(product)]
        regular_total = 0.0
        master_total = 0.0
        priced_count = 0
        cards_out = []

        for product in candidates:
            product_id = product.get("productId")
            if product_id in seen_product_ids:
                continue
            variants = price_map.get(product_id, {})
            ext = {x.get("name"): x.get("value") for x in product.get("extendedData", [])}
            regular = standard_price(variants)
            cards_out.append({"id": product_id, "name": product.get("name", "Unknown"), "number": ext.get("Number", ""), "rarity": ext.get("Rarity", ""), "image": product.get("imageUrl", ""), "regular_price": regular, "variants": variants})
            if not variants:
                continue
            seen_product_ids.add(product_id)
            # Prefer the standard non-foil printing; fall back only if absent.
            regular_total += regular
            master_total += sum(standard_variants(variants).values())
            priced_count += 1

        if candidates:
            (DATA / "cards").mkdir(parents=True, exist_ok=True)
            (DATA / "cards" / f"{group_id}.json").write_text(json.dumps({"set_id": group_id, "set_name": name, "cards": cards_out}, indent=2) + "\n")
            buckets[category].append({
                "id": group_id,
                "category": category,
                "name": name,
                "era": set_metadata.get(str(group_id), {}).get("series") or era(name),
                "series": set_metadata.get(str(group_id), {}).get("series"),
                "release_date": set_metadata.get(str(group_id), {}).get("release_date"),
                "release_order": set_metadata.get(str(group_id), {}).get("release_order"),
                "set_type": set_type_for_group(name, category),
                "regular_value": round(regular_total, 2),
                "master_estimate": round(master_total, 2),
                "card_count": len(candidates),
                "priced_count": priced_count,
                "coverage": round(priced_count / len(candidates), 4),
                "change_7d": None,
                "change_30d": None,
                "change_90d": None,
                "note": "English singles catalog group. Values are estimates from priced TCGCSV card entries; variant checklist is still provisional."
            })

    # Save all three categories in daily snapshots. Older snapshots are mapped
    # to the current category assignment by group ID, preserving usable history.
    sets = buckets["main"] + buckets["special"] + buckets["promos"]
    category_by_id = {item["id"]: item["category"] for item in sets}
    allowed_ids = set(category_by_id)
    snapshots_by_date = {}
    for path in sorted(HIST.glob("*.json")):
        try:
            snapshot = json.loads(path.read_text())
            kept = []
            for item in snapshot.get("sets", []):
                if item.get("id") in allowed_ids:
                    item["category"] = category_by_id[item["id"]]
                    kept.append(item)
            snapshot["sets"] = kept
            snapshots_by_date[snapshot["as_of"]] = snapshot
        except Exception as error:
            print("could not read snapshot", path, error)

    snapshots_by_date[today] = {"as_of": today, "sets": sets}
    snapshots = [snapshots_by_date[key] for key in sorted(snapshots_by_date)]

    for current in sets:
        for days, key in ((7, "change_7d"), (30, "change_30d"), (60, "change_60d"), (90, "change_90d"), (365, "change_365d")):
            cutoff = datetime.fromisoformat(today).date() - timedelta(days=days)
            prior = [snap for snap in snapshots if date_of(snap) <= cutoff]
            if prior:
                old = next((item for item in prior[-1]["sets"] if item["id"] == current["id"]), None)
                if old and old.get("regular_value"):
                    current[key] = pct_change(current["regular_value"], old["regular_value"])

    def bucket_summary(category):
        items = buckets[category]
        card_count = sum(x["card_count"] for x in items)
        priced_count = sum(x["priced_count"] for x in items)
        return {
            "market_value": round(sum(x["regular_value"] for x in items), 2),
            "set_count": len(items),
            "card_count": card_count,
            "priced_count": priced_count,
            "coverage": round(priced_count / card_count, 4) if card_count else None,
        }

    summary_changes = {}
    for days, key in ((7, "change_7d"), (30, "change_30d"), (90, "change_90d"), (365, "change_365d")):
        cutoff = datetime.fromisoformat(today).date() - timedelta(days=days)
        prior = [snap for snap in snapshots if date_of(snap) <= cutoff]
        if not prior:
            summary_changes[key] = None
            continue
        old_items = [x for x in prior[-1]["sets"] if x.get("category") == "main"]
        current_items = buckets["main"]
        old_by_id = {x["id"]: x for x in old_items}
        current_by_id = {x["id"]: x for x in current_items}
        shared = set(old_by_id) & set(current_by_id)
        old_total = sum(old_by_id[i]["regular_value"] for i in shared)
        new_total = sum(current_by_id[i]["regular_value"] for i in shared)
        summary_changes[key] = pct_change(new_total, old_total) if old_total else None

    category_history = {}
    for category in ("main", "special", "promos"):
        category_history[category] = {}
        for label, days in (("7d", 7), ("30d", 30), ("90d", 90), ("365d", 365), ("all", None)):
            start_date = datetime.fromisoformat(today).date() - timedelta(days=days) if days else None
            chosen = [snap for snap in snapshots if start_date is None or date_of(snap) >= start_date]
            if len(chosen) < 2:
                category_history[category][label] = []
                continue
            base = {x["id"]: x["regular_value"] for x in chosen[0]["sets"]
                    if x.get("category") == category and x.get("regular_value")}
            points = []
            for snap in chosen:
                values = {x["id"]: x["regular_value"] for x in snap["sets"]
                          if x.get("category") == category and x.get("regular_value")}
                shared = set(base) & set(values)
                base_total = sum(base[i] for i in shared)
                current_total = sum(values[i] for i in shared)
                if base_total:
                    points.append({"date": snap["as_of"], "index": round(current_total / base_total * 100, 2)})
            category_history[category][label] = points

    main_summary = bucket_summary("main")
    summary = {
        "regular_market_value": main_summary["market_value"],
        "change_7d": summary_changes["change_7d"],
        "change_30d": summary_changes["change_30d"],
        "change_90d": summary_changes["change_90d"],
        "change_365d": summary_changes.get("change_365d"),
        "set_count": main_summary["set_count"],
        "card_count": main_summary["card_count"],
        "priced_count": main_summary["priced_count"],
        "coverage": main_summary["coverage"],
        "special": bucket_summary("special"),
        "promos": bucket_summary("promos"),
    }
    output = {
        "as_of": today,
        "summary": summary,
        "sets": sorted(buckets["main"], key=lambda x: x["name"].lower()),
        "special_sets": sorted(buckets["special"], key=lambda x: x["name"].lower()),
        "pokemon_sets": sorted(buckets["main"] + buckets["special"], key=lambda x: (x.get("release_date") or "9999-12-31", x.get("release_order") if x.get("release_order") is not None else 99999, 0 if x.get("category") == "main" else 1, x["name"].lower())),
        "promo_sets": sorted(buckets["promos"], key=lambda x: x["name"].lower()),
        "history": category_history["main"],
        "category_history": category_history,
    }
    (DATA / "market.json").write_text(json.dumps(output, indent=2) + "\n")
    (HIST / f"{today}.json").write_text(json.dumps({"as_of": today, "sets": sets}, indent=2) + "\n")
    print("Updated category counts:", {key: len(value) for key, value in buckets.items()})
    print("Main expansion card price coverage:", main_summary["priced_count"], "/", main_summary["card_count"])
    print("Special-set market value:", summary["special"]["market_value"])
    print("Promo market value:", summary["promos"]["market_value"])

if __name__ == "__main__":
    main()
