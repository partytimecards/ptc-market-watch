import json, os, requests

KEY = os.environ["REEF_API_KEY"]
BASE = "https://api.reefapi.com/altxyz/v1/search"
tests = [
    ("Chilling Reign Beedrill 3", "003/198"),
    ("Chilling Reign Celebi V 7", "007/198"),
    ("Chilling Reign Weedle 1", "001/198"),
]
for query, local_number in tests:
    r = requests.post(BASE, headers={"x-api-key": KEY, "content-type": "application/json"},
        json={"query": query, "category": "pokemon", "year_min": 2021, "year_max": 2021,
              "enrich": False, "page": 1, "limit": 50}, timeout=90)
    r.raise_for_status()
    body = r.json()
    if not body.get("ok"):
        raise RuntimeError(str(body.get("error")))
    rows = (body.get("data") or {}).get("rows") or []
    compact = []
    for x in rows:
        compact.append({k:x.get(k) for k in ("name","set","number","year","variety","subject")})
    print("QUERY", local_number, "rows", len(rows), json.dumps(compact, ensure_ascii=False))
