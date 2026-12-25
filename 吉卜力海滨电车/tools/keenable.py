#!/usr/bin/env python3
"""Keenable search/fetch for the Cue team, using son's own API key.

Key lookup order (never hardcode the key in this file):
  1. environment variable KEENABLE_API_KEY
  2. file ~/.keenable_api_key (single line, chmod 600 recommended)
Falls back to the public keyless endpoints when no key is configured.

Usage:
  python3 keenable.py search "query" [--objective "..."] [--max-results 5]
  python3 keenable.py fetch URL [URL ...] [--max-chars 20000]
"""
import argparse, json, os, sys, urllib.request

BASE = "https://api.keenable.ai/v1"

def load_key():
    key = os.environ.get("KEENABLE_API_KEY", "").strip()
    if key:
        return key
    path = os.path.expanduser("~/.keenable_api_key")
    if os.path.exists(path):
        with open(path) as f:
            return f.read().strip()
    return ""

def call(endpoint, payload):
    key = load_key()
    url = f"{BASE}/{endpoint}" if key else f"{BASE}/{endpoint}/public"
    headers = {"Content-Type": "application/json", "X-Keenable-Title": "cue-team"}
    if key:
        headers["X-API-Key"] = key
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode())

def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--objective", default=None)
    s.add_argument("--max-results", type=int, default=5)
    f = sub.add_parser("fetch")
    f.add_argument("urls", nargs="+")
    f.add_argument("--max-chars", type=int, default=20000)
    a = p.parse_args()
    if a.cmd == "search":
        payload = {"query": a.query, "max_results": a.max_results}
        if a.objective:
            payload["objective"] = a.objective
        out = call("search", payload)
    else:
        out = call("fetch", {"urls": a.urls, "content": {"max_chars": a.max_chars}})
    out["_channel"] = "api-key" if load_key() else "public"
    print(json.dumps(out, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
