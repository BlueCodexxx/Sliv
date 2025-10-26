#!/usr/bin/env python3
"""
Reads api.json, for each channel performs a GET to API_URL?id=<id>,
extracts the hdnea token from the returned "m3u8" value, appends the token
to PlaybackUrl (if not already present) and writes rest_api.json.
"""

import os
import json
import re
import sys
from urllib.parse import urlparse, urlunparse, parse_qs, urlencode

try:
    import requests
except ImportError:
    print("Missing 'requests' library. Install with: pip install requests", file=sys.stderr)
    sys.exit(2)

API_BASE = os.getenv("API_URL")  # e.g. https://allinonereborn.online/sony/ptest.php
INPUT_FILE = os.getenv("INPUT_FILE", "api.json")
OUTPUT_FILE = os.getenv("OUTPUT_FILE", "rest_api.json")
TIMEOUT = 15

if not API_BASE:
    print("Environment variable API_URL is required (base URL, without ?id=).", file=sys.stderr)
    sys.exit(1)

# load input
with open(INPUT_FILE, "r", encoding="utf-8") as f:
    data = json.load(f)

def extract_hdnea_token_from_text(text):
    """
    Find the hdnea=... token inside any 'm3u8' value in the response text.
    Returns token string like 'hdnea=exp=...~acl=/*~id=...~hmac=...'
    or None if not found.
    """
    # try common pattern "m3u8":"...?...hdnea=......"
    m = re.search(r'"m3u8"\s*:\s*"(https?[^"]*?\?([^"]*hdnea=[^"]+))"', text)
    if m:
        # group(2) is query portion that contains hdnea=...
        # but better extract hdnea=... up to end (until " or space)
        qmatch = re.search(r'(hdnea=[^"&\s]+(?:~[^"&\s]+)*)', m.group(1))
        if qmatch:
            return qmatch.group(1)
    # fallback: search anywhere for hdnea=... pattern
    qmatch = re.search(r'(hdnea=[A-Za-z0-9=_~\-\.\%:]+)', text)
    if qmatch:
        return qmatch.group(1)
    return None

updated = False

for key, item in data.items():
    if not isinstance(item, dict):
        continue
    item_id = item.get("id") or key
    if not item_id:
        print(f"Skipping {key}: no id found", file=sys.stderr)
        continue

    url = f"{API_BASE}?id={item_id}"
    try:
        r = requests.get(url, timeout=TIMEOUT)
        r.raise_for_status()
        text = r.text
    except Exception as e:
        print(f"Request failed for id={item_id} -> {e}", file=sys.stderr)
        continue

    token = extract_hdnea_token_from_text(text)
    if not token:
        print(f"No hdnea token found for id={item_id}", file=sys.stderr)
        continue

    # ensure token starts with 'hdnea=' (it should)
    if not token.startswith("hdnea="):
        print(f"Unexpected token for id={item_id}: {token}", file=sys.stderr)
        continue

    # Append token to PlaybackUrl (if not already present)
    playback = item.get("PlaybackUrl", "")
    if not playback:
        print(f"No PlaybackUrl in {key}, skipping", file=sys.stderr)
        continue

    # If PlaybackUrl already has query string, append '&' else '?'
    if "?" in playback:
        if "hdnea=" in playback:
            print(f"PlaybackUrl for {key} already contains hdnea, skipping update.", file=sys.stderr)
            continue
        new_playback = playback + "&" + token
    else:
        new_playback = playback + "?" + token

    item["PlaybackUrl"] = new_playback
    data[key] = item
    updated = True
    print(f"Updated {key} PlaybackUrl with token from {url}")

if updated:
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
    print(f"Wrote updated data to {OUTPUT_FILE}")
else:
    print("No updates made.")

