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
        if "chilling reign" in set_text.lower() and (row_year is None or int(row_year) == YEAR) and not re.search(r"\b(japanese|korean|spanish|french|german|italian|portuguese|chinese)\b", set_text + " " + str(row.get("name") or ""), re.I):
            scoped.append(row)

    # Match on set + collector number + card identity. Never choose among ambiguous candidates.
    by_number = {}
    for row in scoped:
        by_number.setdefault(card_number(row.get("number")), []).append(row)

    matches, unmatched, ambiguous = [], [], []
    for card in local_cards:
        number = card_number(card.get("number"))
        candidates = by_number.get(number, []) if number else []
        local_base_name = re.sub(r"\s*\([^)]*\)\s*", "", str(card.get("name") or ""))
        local_name = norm(local_base_name)
        exact = []
        for row in candidates:
            subject = norm(row.get("subject"))
            alt_name = norm(row.get("name"))
            variety = norm(row.get("variety"))
            # ALT often separates the Pokémon/card subject from its print treatment.
            identity = subject or alt_name
            combined = identity + variety
            if local_name == identity or local_name == combined:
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
    # Search exact local checklist entries individually when broad set search missed them.
    credit_response = SESSION.get("https://api.reefapi.com/account/v1/credits", timeout=30)
    credit_response.raise_for_status()
    credit_body = credit_response.json()
    credit_data = credit_body.get("data") or credit_body
    remaining = credit_data.get("remaining")
    print(f"CREDITS_BEFORE_TARGETED_SEARCH remaining={remaining}")

    pending_cards = [x for x in local_cards if not any(m["local"].get("id") == x.get("id") for m in matches)]
    max_targeted = len(pending_cards)
    if remaining is not None:
        max_targeted = min(max_targeted, max(0, (int(remaining) - 150) // 3))
    targeted_matches, targeted_ambiguous = [], []
    targeted_checked = pending_cards[:max_targeted]
    for idx, card in enumerate(targeted_checked, 1):
        number = card_number(card.get("number"))
        query = f"{SET_NAME} {card.get('name', '')} {number}"
        result = call("search", {
            "query": query,
            "category": "pokemon",
            "year_min": YEAR,
            "year_max": YEAR,
            "enrich": False,
            "page": 1,
            "limit": 50
        })
        candidates = []
        for row in get_rows(result.get("data")):
            set_text = str(row.get("set") or "")
            combined_text = set_text + " " + str(row.get("name") or "") + " " + str(row.get("variety") or "")
            if "chilling reign" not in set_text.lower():
                continue
            if re.search(r"\\b(japanese|korean|spanish|french|german|italian|portuguese|chinese)\\b", combined_text, re.I):
                continue
            if card_number(row.get("number")) != number:
                continue
            local_base = re.sub(r"\\s*\\([^)]*\\)\\s*", "", str(card.get("name") or ""))
            local_norm = norm(local_base)
            subject_norm = norm(row.get("subject"))
            if local_norm == subject_norm:
                candidates.append(row)
        unique = {r.get("card_id"): r for r in candidates if r.get("card_id")}
        if len(unique) == 1:
            targeted_matches.append({"local": card, "alt": next(iter(unique.values()))})
        elif len(unique) > 1:
            targeted_ambiguous.append({"number": card.get("number"), "name": card.get("name"), "candidates": len(unique)})
        if idx % 20 == 0:
            print(f"TARGETED_PROGRESS checked={idx}/{len(targeted_checked)} matched={len(targeted_matches)} ambiguous={len(targeted_ambiguous)}")
        time.sleep(0.12)

    all_matches = matches + targeted_matches
    matched_local_ids = {m["local"].get("id") for m in all_matches}
    final_unmatched = [c for c in local_cards if c.get("id") not in matched_local_ids and not any(a.get("number") == c.get("number") for a in targeted_ambiguous)]
    print(f"TARGETED_SEARCH checked={len(targeted_checked)} newly_matched={len(targeted_matches)} ambiguous={len(targeted_ambiguous)}")
    print(f"FINAL_MATCHING matched={len(all_matches)} of {len(local_cards)} unmatched={len(final_unmatched)} ambiguous={len(ambiguous) + len(targeted_ambiguous)}")
    if targeted_ambiguous:
        print("TARGETED_AMBIGUOUS_SAMPLE " + json.dumps(targeted_ambiguous[:10], ensure_ascii=False))
    print("NOTE: This matching run does not write ALT sales data or prices to the public repository.")
    print("NOTE: Do not publish transaction data until ReefAPI/source display permissions are confirmed.")

if __name__ == "__main__":
    main()
