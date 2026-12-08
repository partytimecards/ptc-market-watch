#!/usr/bin/env python3
"""Backfill weekly English Pokémon set-value snapshots from a public archive mirror."""
import io, json, re, tarfile, time, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from build_market import BASE, classify_group, fetch, num

ROOT = Path(__file__).resolve().parents[1]
HIST = ROOT / "data" / "history"
MIRROR = "https://raw.githubusercontent.com/landonrroy/pokefolio-data/main/data"
START = date(2024, 2, 8)
UA = "PTC-Market-Watch/1.0"

def get_bytes(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()

def chosen_price(rows):
    vals = {}
    for row in rows:
        value = num(row.get("marketPrice")) or num(row.get("midPrice"))
        if value and value > 0:
            vals[str(row.get("subTypeName") or "Unknown")] = value
    standard = {k: v for k, v in vals.items() if "1st edition" not in k.lower()}
    eligible = standard or vals
    for key in ("Normal", "Unlimited", "Unlimited Holofoil", "Holofoil",
                "Unlimited Reverse Holofoil", "Reverse Holofoil"):
        if key in eligible:
            return eligible[key]
    return next(iter(eligible.values()), None)

def main():
    HIST.mkdir(parents=True, exist_ok=True)
    today = datetime.now(timezone.utc).date()
    groups = fetch(BASE + "/groups")
    groups.sort(key=lambda g: {"main": 0, "special": 1, "promos": 2}.get(
        classify_group(g.get("name", "")), 9))
    group_meta = {}
    for group in groups:
        gid, name = group.get("groupId"), group.get("name", "")
        category = classify_group(name)
        if gid is None or not name or category is None:
            continue
        try:
            products = fetch(f"{BASE}/{gid}/products")
        except Exception as e:
            print("catalog skip", name, e)
            continue
        cards = [p for p in products if any(x.get("name") == "Number" and x.get("value") for x in p.get("extendedData", []))]
        cards = [p for p in cards if not re.search(r"booster box|booster pack|elite trainer box|collection box|theme deck|starter deck|display|case|tin|playmat|sleeve|binder|figure", str(p.get("name") or ""), re.I)]
        group_meta[str(gid)] = {"id": gid, "name": name, "category": category, "products": {str(p["productId"]) for p in cards}}
        time.sleep(0.1)

    dates = set()
    d = START
    while d <= today - timedelta(days=1):
        dates.add(d)
        d += timedelta(days=7)
    for offset in (1, 7, 30, 90, 365):
        target = today - timedelta(days=offset)
        if target >= START:
            dates.add(target)
    dates.add(START)
    dates = sorted(dates)
    done = {p.stem for p in HIST.glob("*.json")}
    marker = HIST / ".archive_backfill_v2"
    rebuild_all = not marker.exists()
    for i, day in enumerate(dates, 1):
        stamp = day.isoformat()
        if stamp in done and not rebuild_all:
            continue
        url = f"{MIRROR}/{day.year}/prices-{stamp}.tar.gz"
        try:
            blob = get_bytes(url)
            prices_by_group = {}
            with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as archive:
                for member in archive.getmembers():
                    parts = member.name.strip("./").split("/")
                    if len(parts) < 4 or parts[-1] != "prices" or parts[-3] != "3":
                        continue
                    gid = parts[-2]
                    if gid not in group_meta:
                        continue
                    fobj = archive.extractfile(member)
                    if not fobj:
                        continue
                    payload = json.loads(fobj.read().decode("utf-8"))
                    by_product = {}
                    for row in payload.get("results", []):
                        by_product.setdefault(str(row.get("productId")), []).append(row)
                    prices_by_group[gid] = by_product

            totals = {}
            seen_product_ids = set()
            # group_meta was built in main -> special -> promos order, matching
            # the live importer’s duplicate-product priority.
            for gid, meta in group_meta.items():
                total = 0.0
                priced = 0
                by_product = prices_by_group.get(gid, {})
                for pid in meta["products"]:
                    if pid in seen_product_ids:
                        continue
                    value = chosen_price(by_product.get(pid, []))
                    if value:
                        seen_product_ids.add(pid)
                        total += value
                        priced += 1
                totals[gid] = (round(total, 2), priced)
            sets = []
            for gid, meta in group_meta.items():
                total, priced = totals.get(gid, (0.0, 0))
                if meta["products"]:
                    sets.append({"id": meta["id"], "category": meta["category"], "name": meta["name"],
                                 "regular_value": total, "priced_count": priced,
                                 "card_count": len(meta["products"])})
            if not sets:
                print("No usable card prices for", stamp, "— archive may be unavailable")
                continue
            path = HIST / f"{stamp}.json"
            path.write_text(json.dumps({"as_of": stamp, "sets": sets}, separators=(",", ":")) + "\n")
            print(f"[{i}/{len(dates)}] {stamp}: {len(sets)} groups")
        except Exception as e:
            print("archive unavailable", stamp, str(e)[:240])
    if rebuild_all:
        marker.write_text("Historical snapshots rebuilt with standard print selection.\\n")
        print("Historical price archive rebuild completed.")

if __name__ == "__main__":
    main()
