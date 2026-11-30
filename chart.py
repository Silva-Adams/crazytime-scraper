#!/usr/bin/env python3
"""Build chart.html from the scraper's CSV output.

Uses the most recent scrape in data/segments.csv and all rows in
data/best_multipliers.csv. Open the generated chart.html in any browser.

Usage:
  python3 chart.py                 # reads ./data, writes ./chart.html
  python3 chart.py --data my_data --out my_chart.html
"""
import argparse
import csv
import json
from pathlib import Path

# Segments on the 54-segment Crazy Time wheel.
WHEEL = {"1": 21, "2": 13, "5": 7, "10": 4,
         "Coin Flip": 4, "Cash Hunt": 2, "Pachinko": 2, "Crazy Time": 1}
ORDER = list(WHEEL)


def load(data_dir: Path) -> dict:
    rows = list(csv.DictReader((data_dir / "segments.csv").open(encoding="utf-8")))
    if not rows:
        raise SystemExit("segments.csv is empty - run scraper.py first")
    latest = rows[-1]["scraped_at"]
    rows = [r for r in rows if r["scraped_at"] == latest]
    total = int(rows[0]["total_spins"])
    by_seg = {r["segment"]: r for r in rows}
    segments = []
    for name in ORDER:
        r = by_seg.get(name)
        if not r:
            continue
        p = WHEEL[name] / 54
        segments.append({
            "name": name,
            "hits": int(r["num_spins"]),
            "expected": round(total * p, 1),
            "share": round(int(r["num_spins"]) / total * 100, 1),
            "expected_share": round(p * 100, 1),
            "avg": round(float(r["avg_multiplier"]), 2),
            "since": int(r["spins_since"]),
        })

    best = []
    best_path = data_dir / "best_multipliers.csv"
    if best_path.exists():
        for r in csv.DictReader(best_path.open(encoding="utf-8")):
            best.append({"game": r["game"], "multiplier": float(r["multiplier"]),
                         "when": r["when_utc"][:16].replace("T", " "), "round": r["round_code"]})
    best.sort(key=lambda b: -b["multiplier"])

    return {"total": total, "from": rows[0]["window_from"][:16].replace("T", " "),
            "to": rows[0]["window_to"][:16].replace("T", " "),
            "segments": segments, "best": best}


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Crazy Time Stats</title>
<style>
:root {
  color-scheme: light;
  --surface: #ffffff; --surface-2: #f6f6f4;
  --text-primary: #191919; --text-secondary: #666666;
  --grid: #e6e6e3; --series-1: #257de0; --expected: #191919;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    color-scheme: dark;
    --surface: #191919; --surface-2: #232322;
    --text-primary: #efefef; --text-secondary: #9c9c9c;
    --grid: #333331; --series-1: #338ced; --expected: #efefef;
  }
}
:root[data-theme="dark"] {
  color-scheme: dark;
  --surface: #191919; --surface-2: #232322;
  --text-primary: #efefef; --text-secondary: #9c9c9c;
  --grid: #333331; --series-1: #338ced; --expected: #efefef;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--surface); color: var(--text-primary);
  font: 14px/1.45 Inter, system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width: 820px; margin: 0 auto; padding: 28px 16px 48px; }
h1 { font-size: 22px; margin: 0 0 4px; }
h2 { font-size: 16px; margin: 36px 0 2px; }
.sub { color: var(--text-secondary); margin: 0 0 16px; }
.legend { display: flex; gap: 18px; flex-wrap: wrap; color: var(--text-secondary); font-size: 13px; margin: 8px 0 4px; }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.sw-bar { width: 14px; height: 10px; border-radius: 2px; background: var(--series-1); }
.sw-tick { width: 3px; height: 14px; border-radius: 1px; background: var(--expected); }
svg { display: block; overflow: visible; }
svg text { fill: var(--text-primary); font-size: 13px; }
svg .muted { fill: var(--text-secondary); font-size: 12px; }
svg .hit { cursor: default; }
svg .hit:hover rect.bg { fill: var(--surface-2); }
.tip { position: fixed; pointer-events: none; background: var(--surface); color: var(--text-primary);
  border: 1px solid var(--grid); border-radius: 8px; padding: 8px 10px; font-size: 13px;
  box-shadow: 0 4px 14px rgba(0,0,0,.12); opacity: 0; transition: opacity .08s; max-width: 240px; }
.tip b { display: block; margin-bottom: 2px; }
.tip .row { display: flex; justify-content: space-between; gap: 14px; }
.tip .row span:first-child { color: var(--text-secondary); }
details { margin-top: 14px; }
summary { cursor: pointer; color: var(--text-secondary); font-size: 13px; }
table { border-collapse: collapse; width: 100%; margin-top: 8px; font-size: 13px; }
th, td { text-align: right; padding: 6px 8px; border-bottom: 1px solid var(--grid); }
th:first-child, td:first-child { text-align: left; }
th { color: var(--text-secondary); font-weight: 500; }
.table-wrap { overflow-x: auto; }
.note { color: var(--text-secondary); font-size: 13px; margin-top: 28px; }
</style>
</head>
<body>
<main>
  <h1>Crazy Time: last 24 hours</h1>
  <p class="sub" id="window"></p>

  <h2>Hits per segment vs. wheel odds</h2>
  <p class="sub">Bars show how often each segment landed. The tick shows the count expected from its share of the 54-segment wheel.</p>
  <div class="legend"><span><i class="sw-bar"></i>Actual hits</span><span><i class="sw-tick"></i>Expected hits</span></div>
  <svg id="seg" role="img" aria-label="Bar chart of hits per segment compared with expected hits"></svg>
  <details><summary>Show as table</summary><div class="table-wrap"><table id="seg-table"></table></div></details>

  <h2>Biggest bonus wins</h2>
  <p class="sub">Top multipliers per bonus game reported by the site. The site lists no Pachinko wins.</p>
  <svg id="best" role="img" aria-label="Bar chart of the biggest bonus-game multipliers"></svg>
  <details><summary>Show as table</summary><div class="table-wrap"><table id="best-table"></table></div></details>

  <p class="note">Every spin is independent and random: these numbers describe past spins and can't predict the next one.</p>
</main>
<div class="tip" id="tip"></div>
<script>
const DATA = __DATA__;
const NS = "http://www.w3.org/2000/svg";
const fmt = n => n.toLocaleString("en-US");
const el = (tag, attrs, parent) => { const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; };
const tip = document.getElementById("tip");
function showTip(ev, html) { tip.innerHTML = html; tip.style.opacity = 1; moveTip(ev); }
function moveTip(ev) { const w = tip.offsetWidth, h = tip.offsetHeight;
  let x = ev.clientX + 14, y = ev.clientY + 14;
  if (x + w > innerWidth - 8) x = ev.clientX - w - 14;
  if (y + h > innerHeight - 8) y = ev.clientY - h - 14;
  tip.style.left = x + "px"; tip.style.top = y + "px"; }
function hideTip() { tip.style.opacity = 0; }
const row = (k, v) => `<div class="row"><span>${k}</span><span>${v}</span></div>`;

document.getElementById("window").textContent =
  `${fmt(DATA.total)} spins, ${DATA.from} to ${DATA.to} UTC`;

function niceMax(v) { const p = Math.pow(10, Math.floor(Math.log10(v)));
  for (const m of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (m * p >= v) return m * p; }

// Horizontal bar chart. items: [{label, value, tick?, valueLabel, tipHtml}]
function hbar(svg, items) {
  svg.replaceChildren();
  const W = Math.max(svg.parentNode.clientWidth, 280), labelW = 92, rightPad = 56, rowH = 34, barH = 16, top = 22;
  const H = top + items.length * rowH + 6;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("width", W); svg.setAttribute("height", H);
  const max = niceMax(Math.max(...items.map(d => Math.max(d.value, d.tick || 0))));
  const x = v => labelW + (v / max) * (W - labelW - rightPad);
  for (let i = 0; i <= 4; i++) { const v = max * i / 4, gx = x(v);
    el("line", { x1: gx, x2: gx, y1: top - 6, y2: H - 6, stroke: "var(--grid)", "stroke-width": 1 }, svg);
    el("text", { x: gx, y: top - 10, "text-anchor": "middle", class: "muted" }, svg).textContent = fmt(v); }
  items.forEach((d, i) => {
    const y = top + i * rowH, cy = y + rowH / 2;
    const g = el("g", { class: "hit", tabindex: 0 }, svg);
    el("rect", { class: "bg", x: 0, y, width: W, height: rowH, fill: "transparent", rx: 4 }, g);
    el("text", { x: labelW - 10, y: cy + 4, "text-anchor": "end" }, g).textContent = d.label;
    const bw = Math.max(x(d.value) - labelW, 2);
    // bar anchored at the baseline: square left end, 4px rounded data end
    el("path", { d: `M${labelW},${cy - barH/2} h${bw - 4} a4,4 0 0 1 4,4 v${barH - 8} a4,4 0 0 1 -4,4 h${-(bw - 4)} z`,
      fill: "var(--series-1)" }, g);
    if (d.tick != null) {
      const tx = x(d.tick);
      el("rect", { x: tx - 3.5, y: cy - barH/2 - 5, width: 7, height: barH + 10, rx: 2, fill: "var(--surface)" }, g);
      el("rect", { x: tx - 1.5, y: cy - barH/2 - 4, width: 3, height: barH + 8, rx: 1, fill: "var(--expected)" }, g);
    }
    const end = Math.max(x(d.value), d.tick != null ? x(d.tick) + 4 : 0);
    el("text", { x: end + 8, y: cy + 4, class: "muted" }, g).textContent = d.valueLabel;
    const on = ev => showTip(ev, d.tipHtml);
    g.addEventListener("mouseenter", on); g.addEventListener("mousemove", moveTip);
    g.addEventListener("mouseleave", hideTip);
    g.addEventListener("focus", () => { const r = g.getBoundingClientRect();
      showTip({ clientX: r.left + r.width / 2, clientY: r.top }, d.tipHtml); });
    g.addEventListener("blur", hideTip);
  });
}

function draw() {
hbar(document.getElementById("seg"), DATA.segments.map(s => ({
  label: s.name, value: s.hits, tick: s.expected, valueLabel: fmt(s.hits),
  tipHtml: `<b>${s.name}</b>` + row("Hits", `${fmt(s.hits)} (${s.share}%)`) +
    row("Expected", `${s.expected} (${s.expected_share}%)`) +
    row("Difference", (s.hits - s.expected >= 0 ? "+" : "") + (s.hits - s.expected).toFixed(1)) +
    row("Avg multiplier", "x" + s.avg) + row("Last hit", `${s.since} spins ago`)
})));
hbar(document.getElementById("best"), DATA.best.map(b => ({
  label: b.game, value: b.multiplier, valueLabel: "x" + fmt(b.multiplier),
  tipHtml: `<b>${b.game}: x${fmt(b.multiplier)}</b>` + row("When (UTC)", b.when) + row("Round", b.round)
})));
}
draw();
let rt; addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(draw, 100); });

document.getElementById("seg-table").innerHTML =
  "<tr><th>Segment</th><th>Hits</th><th>Share</th><th>Expected</th><th>Avg multiplier</th><th>Last hit</th></tr>" +
  DATA.segments.map(s => `<tr><td>${s.name}</td><td>${fmt(s.hits)}</td><td>${s.share}%</td>` +
    `<td>${s.expected} (${s.expected_share}%)</td><td>x${s.avg}</td><td>${s.since} spins ago</td></tr>`).join("");

document.getElementById("best-table").innerHTML =
  "<tr><th>Game</th><th>Multiplier</th><th>When (UTC)</th><th>Round</th></tr>" +
  DATA.best.map(b => `<tr><td>${b.game}</td><td>x${fmt(b.multiplier)}</td><td>${b.when}</td><td>${b.round}</td></tr>`).join("");
</script>
</body>
</html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data", help="folder with the scraper's CSVs (default: ./data)")
    ap.add_argument("--out", default="chart.html", help="output HTML file (default: ./chart.html)")
    args = ap.parse_args()
    data = load(Path(args.data))
    html = TEMPLATE.replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
    Path(args.out).write_text(html, encoding="utf-8")
    print(f"wrote {args.out} ({len(data['segments'])} segments, {len(data['best'])} bonus wins)")


if __name__ == "__main__":
    main()
