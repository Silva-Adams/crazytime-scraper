#!/usr/bin/env python3
"""Scrape Crazy Time 24-hour stats from tracksino.com/crazytime.

The page is server-rendered by Nuxt and embeds its data as a JSON payload
(<script id="__NUXT_DATA__">). This script fetches the page, decodes that
payload, and saves the "crazytime-24hours" block.

Outputs (in --out directory, default ./data):
  snapshots/<timestamp>.json  full decoded 24h block, one file per run
  segments.csv                one row per segment per run (spins, avg multiplier, spins since last hit)
  top_slot.csv                one row per segment per run (top slot spins / matches)
  best_multipliers.csv        best results seen; de-duplicated by round_code

Usage:
  python3 scraper.py                 # scrape once
  python3 scraper.py --watch 300     # scrape every 5 minutes until Ctrl+C
"""
import argparse
import csv
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

URL = "https://www.tracksino.com/crazytime"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"
)
SEGMENT_NAMES = {
    "n1": "1", "n2": "2", "n5": "5", "n10": "10",
    "ch": "Cash Hunt", "pa": "Pachinko", "cf": "Coin Flip", "ct": "Crazy Time",
}
# Result codes used in the "best multipliers" lists. 100/300/400 seen in the
# data; 200 (Pachinko) inferred from the pattern.
BONUS_GAMES = {100: "Cash Hunt", 200: "Pachinko", 300: "Coin Flip", 400: "Crazy Time"}
MIN_INTERVAL = 60  # be polite: never poll faster than once a minute


def fetch_html(url: str = URL, retries: int = 3) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read().decode("utf-8")
        except Exception as exc:  # network hiccup: back off and retry
            if attempt == retries:
                raise
            wait = 5 * 2 ** (attempt - 1)
            print(f"fetch failed ({exc}); retrying in {wait}s", file=sys.stderr)
            time.sleep(wait)


def decode_nuxt_payload(html: str) -> dict:
    """Decode Nuxt 3's devalue-style payload into plain Python objects."""
    m = re.search(r'<script[^>]*id="__NUXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        raise ValueError("__NUXT_DATA__ payload not found - page layout may have changed")
    table = json.loads(m.group(1))
    wrappers = {"ShallowReactive", "Reactive", "Ref", "ShallowRef"}
    memo: dict[int, object] = {}

    def resolve(i):
        if not isinstance(i, int) or i < 0:
            return None
        if i in memo:
            return memo[i]
        v = table[i]
        if isinstance(v, list):
            if v and isinstance(v[0], str) and v[0] in wrappers:
                out = resolve(v[1])
            elif v and v[0] == "Date":
                out = v[1]
            elif v and v[0] == "Set":
                out = [resolve(x) for x in v[1:]]
            else:
                out = [resolve(x) for x in v]
        elif isinstance(v, dict):
            out = {k: resolve(x) for k, x in v.items()}
        else:
            out = v
        memo[i] = out
        return out

    return resolve(0)


def scrape() -> dict:
    payload = decode_nuxt_payload(fetch_html())
    data = (payload or {}).get("data", {})
    stats = data.get("crazytime-24hours")
    if not stats:
        raise ValueError("'crazytime-24hours' block not found in payload")
    return stats


def append_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        if new:
            w.writeheader()
        w.writerows(rows)


def iso(ts) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat() if ts else ""


def save(stats: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "snapshots").mkdir(exist_ok=True)
    scraped_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")
    (out / "snapshots" / f"{scraped_at}.json").write_text(json.dumps(stats, indent=1))

    window = {"scraped_at": scraped_at, "window_from": iso(stats.get("from_ts")),
              "window_to": iso(stats.get("to_ts")), "total_spins": stats.get("total_wheel_spins")}

    seg_rows = [
        {**window, "segment": SEGMENT_NAMES.get(k, k), **v}
        for k, v in (stats.get("wheel_results") or {}).items()
    ]
    append_csv(out / "segments.csv",
               list(window) + ["segment", "num_spins", "avg_multiplier", "spins_since"], seg_rows)

    ts_rows = [
        {"scraped_at": scraped_at, "segment": SEGMENT_NAMES.get(k, k), **v}
        for k, v in (stats.get("top_slot_results") or {}).items()
    ]
    append_csv(out / "top_slot.csv", ["scraped_at", "segment", "num_spins", "num_matches"], ts_rows)

    # Best multipliers across all bonus games, de-duplicated by round_code.
    # The game is taken from the result code, not from which list the row came
    # from: the site's generic "best_multipliers" list overlaps the per-game lists.
    best_path = out / "best_multipliers.csv"
    seen = set()
    if best_path.exists():
        with best_path.open(encoding="utf-8") as f:
            seen = {r["round_code"] for r in csv.DictReader(f)}
    best_rows = []
    for source in ("cashhunt_best_multipliers", "crazytime_best_multipliers",
                   "coinflip_best_multipliers", "pachinko_best_multipliers",
                   "best_multipliers"):
        for r in stats.get(source) or []:
            if r["round_code"] in seen:
                continue
            seen.add(r["round_code"])
            code = r.get("result")
            best_rows.append({"round_code": r["round_code"], "when_utc": iso(r.get("when")),
                              "game": BONUS_GAMES.get(code, f"Unknown ({code})"),
                              "result_code": code, "multiplier": r.get("multiplier")})
    append_csv(best_path, ["round_code", "when_utc", "game", "result_code", "multiplier"], best_rows)

    print(f"[{scraped_at}] {stats.get('total_wheel_spins')} spins in last 24h; "
          f"{len(best_rows)} new best-multiplier rows")
    for r in seg_rows:
        print(f"  {r['segment']:>10}: {r['num_spins']:>4} spins, avg x{round(r['avg_multiplier'] or 0, 2)}, "
              f"last hit {r['spins_since']} spins ago")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="data", help="output directory (default: ./data)")
    ap.add_argument("--watch", type=int, metavar="SECONDS",
                    help=f"repeat every N seconds (minimum {MIN_INTERVAL})")
    args = ap.parse_args()
    out = Path(args.out)

    if not args.watch:
        save(scrape(), out)
        return
    interval = max(args.watch, MIN_INTERVAL)
    while True:
        try:
            save(scrape(), out)
        except Exception as exc:
            print(f"scrape failed: {exc}", file=sys.stderr)
        time.sleep(interval)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
