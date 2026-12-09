#!/usr/bin/env python3
"""Private validation run for ALT PSA 10 coverage of the Chilling Reign checklist.

This script intentionally does not write ALT transaction data into the public
repository. It reports only coverage counts and response-shape diagnostics.
"""
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
SET_ID = "2807"
SET_NAME = "Chilling Reign"
YEAR = 2021
API = "https://api.reefapi.com/altxyz/v1"
KEY = os.environ.get("REEF_API_KEY")
if not KEY:
    raise SystemExit("Missing REEF_API_KEY GitHub Actions secret")

SESSION = requests.Session()
SESSION.headers.update({"x-api-key": KEY, "content-type": "application/json"})

def call(endpoint, payload):
    response = SESSION.post(f"{API}/{endpoint}", json=payload, timeout=120)
    response.raise_for_status()
    body = response.json()
    if not body.get("ok"):
        error = body.get("error") or {}
        raise RuntimeError(f"{endpoint} failed: {error.get('code', 'unknown')} {error.get('message', '')}")
    return body

def norm(value):
    value = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", value)

def card_number(value):
    value = str(value or "").strip().split("/")[0]
    digits = re.sub(r"\D", "", value)
    return str(int(digits)) if digits else ""

def get_rows(data):
    if isinstance(data, dict):
        rows = data.get("rows")
        if isinstance(rows, list):
            return rows
    return []

def main():
    card_file = ROOT / "data" / "cards" / f"{SET_ID}.json"
    local = json.loads(card_file.read_text(encoding="utf-8"))
    local_cards = local.get("cards", [])
    print(f"LOCAL_CHECKLIST set={SET_NAME} set_id={SET_ID} cards={len(local_cards)}")

    alt_rows = []
    page = 1
    page_meta = []
    while page <= 30:
        result = call("search", {
            "query": SET_NAME,
            "category": "pokemon",
            "year_min": YEAR,
            "year_max": YEAR,
            "enrich": False,
            "page": page,
            "limit": 50
        })
        rows = get_rows(result.get("data"))
        alt_rows.extend(rows)
        page_meta.append({"page": page, "rows": len(rows), "record_count": (result.get("meta") or {}).get("record_count")})
        if len(rows) < 50:
            break
        page += 1
        time.sleep(0.15)

    scoped = []
    for row in alt_rows:
        set_text = str(row.get("set") or "")
        row_year = row.get("year")
        if "chilling reign" in set_text.lower() and (row_year is None or int(row_year) == YEAR) and not re.search(r"\\b(japanese|korean|spanish|french|german|italian|portuguese|chinese)\\b", set_text + " " + str(row.get("name") or ""), re.I):
            scoped.append(row)

    # Match on set + collector number + card identity. Never choose among ambiguous candidates.
    by_number = {}
    for row in scoped:
        by_number.setdefault(card_number(row.get("number")), []).append(row)

    matches, unmatched, ambiguous = [], [], []
    for card in local_cards:
        number = card_number(card.get("number"))
        candidates = by_number.get(number, []) if number else []
        local_base_name = re.sub(r"\\s*\\([^)]*\\)\\s*", "", str(card.get("name") or ""))
        local_name = norm(local_base_name)
        exact = []
        for row in candidates:
            subject = norm(row.get("subject"))
            alt_name = norm(row.get("name"))
            variety = norm(row.get("variety"))
            # ALT often separates the Pokémon/card subject from its print treatment.
            identity = subject or alt_name
            combined = identity + variety
            if local_name == identity or local_name == combined or local_name in alt_name:
                exact.append(row)
        unique = {r.get("card_id"): r for r in exact if r.get("card_id")}
        if len(unique) == 1:
            row = next(iter(unique.values()))
            matches.append({"local": card, "alt": row})
        elif len(unique) > 1:
            ambiguous.append({"number": card.get("number"), "name": card.get("name"), "candidates": len(unique)})
        else:
            unmatched.append({"number": card.get("number"), "name": card.get("name"), "same_number_candidates": len(candidates)})

    print(f"ALT_SEARCH pages={len(page_meta)} rows={len(alt_rows)} chilling_reign_rows={len(scoped)}")
    print("ALT_SEARCH_PAGE_COUNTS " + json.dumps(page_meta))
    for sample_number in ("1", "7", "160", "199"):
        print("NUMBER_CANDIDATES " + sample_number + " " + json.dumps([{k:r.get(k) for k in ("name","set","number","year","variety","subject")} for r in by_number.get(sample_number, [])[:12]], ensure_ascii=False))
    print(f"MATCHING exact_matches={len(matches)} unmatched={len(unmatched)} ambiguous={len(ambiguous)}")
    if unmatched:
        print("UNMATCHED_SAMPLE " + json.dumps(unmatched[:12], ensure_ascii=False))
        for local_sample in unmatched[:3]:
            n = card_number(local_sample.get("number"))
            print("ALT_CANDIDATES_FOR_NUMBER " + json.dumps([{k:r.get(k) for k in ("name","set","number","year","variety","subject","language","language_name","card_language")} for r in by_number.get(n, [])[:12]], ensure_ascii=False))
    if ambiguous:
        print("AMBIGUOUS_SAMPLE " + json.dumps(ambiguous[:12], ensure_ascii=False))
    if not matches:
        raise SystemExit("No exact matches; stopping before any sales requests.")
    if len(matches) < 50:
        print("MATCH_COVERAGE_TOO_LOW_FOR_BULK_TEST: stopping before additional sales requests until the catalog match is resolved.")
        raise SystemExit(0)

    ids = [m["alt"]["card_id"] for m in matches]
    sales_total = 0
    cards_with_sales = 0
    batch_reports = []
    for start in range(0, len(ids), 20):
        batch = ids[start:start + 20]
        result = call("card_sales_bulk", {
            "card_ids": batch,
            "grade": "PSA 10",
            "skipped": "exclude",
            "sort": "date_desc",
            "page": 1,
            "limit": 1000
        })
        data = result.get("data") or {}
        # Only inspect response structure and counts; never print or persist transaction values.
        containers = []
        if isinstance(data, dict):
            for key in ("cards", "results", "rows", "sales"):
                value = data.get(key)
                if isinstance(value, (list, dict)):
                    containers.append((key, value))
        batch_sale_count = 0
        batch_cards_with_sales = 0
        card_shape_sample = []
        shape = {}
        for key, value in containers:
            if isinstance(value, list):
                shape[key] = {"type": "list", "items": len(value)}
                for item in value:
                    if isinstance(item, dict):
                        if len(card_shape_sample) < 2:
                            card_shape_sample.append({k: (type(v).__name__, len(v) if isinstance(v, (list, dict)) else None) for k, v in item.items()})
                        sale_list = next((item.get(k) for k in ("sales", "rows", "results") if isinstance(item.get(k), list)), None)
                        if sale_list is not None:
                            batch_sale_count += len(sale_list)
                            batch_cards_with_sales += bool(sale_list)
                        elif key == "sales":
                            batch_sale_count += 1
            else:
                shape[key] = {"type": "object", "keys": list(value.keys())[:12]}
                for item in value.values():
                    if isinstance(item, dict):
                        sale_list = next((item.get(k) for k in ("sales", "rows", "results") if isinstance(item.get(k), list)), None)
                        if sale_list is not None:
                            batch_sale_count += len(sale_list)
                            batch_cards_with_sales += bool(sale_list)
        sales_total += batch_sale_count
        cards_with_sales += batch_cards_with_sales
        batch_reports.append({
            "cards_requested": len(batch),
            "top_level_data_keys": list(data.keys())[:20] if isinstance(data, dict) else [],
            "response_shape": shape,
            "card_item_shapes": card_shape_sample,
            "sales_count_detected": batch_sale_count,
            "cards_with_sales_detected": batch_cards_with_sales,
            "api_record_count": (result.get("meta") or {}).get("record_count")
        })
        print("SALES_BATCH " + json.dumps(batch_reports[-1]))
        time.sleep(0.2)

    print(f"PSA10_SALES_TEST_COMPLETE matched_cards={len(matches)} batches={len(batch_reports)} detected_sales={sales_total} cards_with_sales_detected={cards_with_sales}")
    print("NOTE: No ALT sales records or prices were written to the public repository.")
    print("NOTE: This validation is not publication approval; confirm source-data display/redistribution permissions first.")

if __name__ == "__main__":
    main()
