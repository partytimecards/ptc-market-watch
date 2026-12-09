#!/usr/bin/env python3
"""Read-only ALT PSA 10 pilot for selected Chilling Reign chase cards.

Uses REEF_API_KEY from the Actions secret. Does not write files, commit data,
or modify the website. Logs aggregate sale statistics only.
"""
import os, re, statistics, time
from datetime import datetime, timezone
import requests

API = "https://api.reefapi.com/altxyz/v1"
KEY = os.environ.get("REEF_API_KEY")
if not KEY:
    raise SystemExit("Missing REEF_API_KEY secret")
S = requests.Session()
S.headers.update({"x-api-key": KEY, "content-type": "application/json"})

TARGETS = [
    {"name": "Blaziken VMAX Alternate Art", "number": "201", "query": "Chilling Reign Blaziken VMAX 201"},
    {"name": "Galarian Moltres V Alternate Art", "number": "177", "query": "Chilling Reign Galarian Moltres V 177"},
    {"name": "Shadow Rider Calyrex VMAX Alternate Art", "number": "205", "query": "Chilling Reign Shadow Rider Calyrex VMAX 205"},
    {"name": "Galarian Slowking V Alternate Art", "number": "179", "query": "Chilling Reign Galarian Slowking V 179"},
    {"name": "Zeraora V Alternate Art", "number": "166", "query": "Chilling Reign Zeraora V 166"},
    {"name": "Tornadus V Alternate Art", "number": "185", "query": "Chilling Reign Tornadus V 185"},
]

def api(endpoint, payload, credits):
    r = S.post(f"{API}/{endpoint}", json=payload, timeout=120)
    r.raise_for_status()
    body = r.json()
    if not body.get("ok"):
        raise RuntimeError(f"{endpoint} API error: {(body.get('error') or {}).get('message', 'unknown')}")
    return body.get("data") or {}, body.get("meta") or {}, credits

def rows_from(data):
    if isinstance(data, dict):
        for key in ("rows", "results", "cards", "items"):
            v = data.get(key)
            if isinstance(v, list):
                return v
    if isinstance(data, list):
        return data
    return []

def ncard(value):
    s = str(value or "").split("/")[0]
    digits = re.sub(r"\D", "", s)
    return str(int(digits)) if digits else ""

def english_candidate(row):
    text = " ".join(str(row.get(k) or "") for k in ("name","set","variety","subject","language","language_name"))
    return not re.search(r"\b(japanese|korean|spanish|french|german|italian|portuguese|chinese)\b", text, re.I)

def find_sale_lists(node, path=""):
    found = []
    if isinstance(node, dict):
        for k, v in node.items():
            if isinstance(v, list) and k.lower() in ("sales", "rows", "transactions"):
                if any(isinstance(x, dict) and any(z in x for z in ("price","sale_price","sold_price")) for x in v):
                    found.append((path + "/" + k, v))
            found.extend(find_sale_lists(v, path + "/" + str(k)))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            found.extend(find_sale_lists(v, path + f"/{i}"))
    return found

def get_price(s):
    for k in ("price","sale_price","sold_price","amount"):
        v = s.get(k)
        try:
            if v is not None:
                return float(v)
        except (ValueError, TypeError):
            pass
    return None

def get_date(s):
    for k in ("date","sold_at","sale_date","created_at","timestamp"):
        v = s.get(k)
        if v is None:
            continue
        if isinstance(v, (int,float)):
            try:
                return datetime.fromtimestamp(v, tz=timezone.utc).date()
            except Exception:
                continue
        try:
            return datetime.fromisoformat(str(v).replace("Z","+00:00")).date()
        except Exception:
            try:
                return datetime.strptime(str(v)[:10], "%Y-%m-%d").date()
            except Exception:
                continue
    return None

def summarize_sales(sales):
    valid = []
    for s in sales:
        if not isinstance(s, dict):
            continue
        grade = str(s.get("grade") or "").upper()
        if grade and grade != "PSA 10":
            continue
        price, date = get_price(s), get_date(s)
        if price is not None and date is not None:
            valid.append((date, price, s.get("marketplace")))
    valid.sort()
    if not valid:
        return {"sales": 0, "earliest": None, "latest": None, "median": None, "latest_sale": None,
                "sales_7d": 0, "sales_30d": 0, "sales_90d": 0, "sales_1y": 0}
    today = datetime.now(timezone.utc).date()
    prices = [x[1] for x in valid]
    latest = valid[-1]
    return {
        "sales": len(valid),
        "earliest": str(valid[0][0]),
        "latest": str(latest[0]),
        "median": round(statistics.median(prices), 2),
        "latest_sale": {"date": str(latest[0]), "price": round(latest[1],2), "marketplace": latest[2]},
        "sales_7d": sum(1 for x in valid if (today-x[0]).days <= 7),
        "sales_30d": sum(1 for x in valid if (today-x[0]).days <= 30),
        "sales_90d": sum(1 for x in valid if (today-x[0]).days <= 90),
        "sales_1y": sum(1 for x in valid if (today-x[0]).days <= 365),
    }

def main():
    print("PILOT=ALT PSA 10 actual completed sales; Chilling Reign chase cards")
    matched = []
    for t in TARGETS:
        data, meta, _ = api("search", {
            "query": t["query"], "category": "pokemon", "year_min": 2021, "year_max": 2021,
            "grade": "PSA 10", "enrich": False, "page": 1, "limit": 50
        }, 3)
        candidates = []
        for row in rows_from(data):
            if "chilling reign" not in str(row.get("set") or "").lower():
                continue
            if ncard(row.get("number")) != t["number"] or not english_candidate(row):
                continue
            candidates.append(row)
        # Do not silently select between distinct printings/records.
        unique = {str(x.get("card_id")): x for x in candidates if x.get("card_id")}
        if len(unique) == 1:
            row = next(iter(unique.values()))
            matched.append((t, row))
            print("CARD_MATCH", {"target": t["name"], "number": t["number"], "card_id": row.get("card_id"),
                "alt_name": row.get("name"), "subject": row.get("subject"), "variety": row.get("variety"),
                "psa10_population": row.get("in_grade") or row.get("pop")})
        else:
            print("CARD_MATCH_NOT_UNIQUE", {"target": t["name"], "number": t["number"], "candidates": len(unique),
                "candidate_summaries": [{"name":x.get("name"),"subject":x.get("subject"),"variety":x.get("variety")} for x in unique.values()]})
        time.sleep(0.15)

    if not matched:
        print("NO_UNAMBIGUOUS_MATCHES; no sales request made.")
        return

    ids = [str(row["card_id"]) for _, row in matched]
    data, meta, _ = api("card_sales_bulk", {
        "card_ids": ids, "grade": "PSA 10", "skipped": "exclude",
        "sort": "date_desc", "page": 1, "limit": 1000
    }, 2)
    print("BULK_RESPONSE_META", {"record_count": meta.get("record_count"), "latency_ms": meta.get("latency_ms"),
        "top_level_keys": list(data.keys()) if isinstance(data, dict) else type(data).__name__})

    # The bulk endpoint groups results per card. Locate each card's sales without logging raw rows.
    for t, row in matched:
        cid = str(row["card_id"])
        per_card = None
        if isinstance(data, dict):
            for key in (cid, "cards", "results", "data"):
                v = data.get(key)
                if key == cid and isinstance(v, (dict,list)):
                    per_card = v
                    break
                if isinstance(v, list):
                    hit = next((x for x in v if isinstance(x,dict) and str(x.get("card_id") or x.get("id")) == cid), None)
                    if hit is not None:
                        per_card = hit
                        break
                if isinstance(v, dict) and cid in v:
                    per_card = v[cid]
                    break
        if per_card is None:
            # Some response versions key rows under data.cards; fall back to matching id in nested objects.
            def locate(node):
                if isinstance(node, dict):
                    if str(node.get("card_id") or node.get("id") or "") == cid:
                        return node
                    for v in node.values():
                        hit = locate(v)
                        if hit is not None: return hit
                elif isinstance(node, list):
                    for v in node:
                        hit = locate(v)
                        if hit is not None: return hit
                return None
            per_card = locate(data) or data
        sale_lists = find_sale_lists(per_card)
        sales = max((lst for _,lst in sale_lists), key=len, default=[])
        summary = summarize_sales(sales)
        print("PSA10_SALES_SUMMARY", {"card": t["name"], "number": t["number"], **summary,
            "sale_rows_returned": len(sales), "pagination_note": "page 1 only; inspect has_more/failed metadata before treating as complete"})
    print("NO_FILES_WRITTEN=1")
    print("NO_WEBSITE_OR_RAW_MARKET_CHANGES=1")
    print("ALT_ESTIMATED_VALUES_USED=0")

if __name__ == "__main__":
    main()
