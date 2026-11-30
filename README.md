# Crazy Time Stats Scraper

A small Python script that collects Crazy Time statistics from
[tracksino.com/crazytime](https://www.tracksino.com/crazytime) and saves them to CSV and JSON files.

It needs only the Python standard library, so there is nothing to install.

## Requirements

- Python 3.9 or newer
- Internet access to `www.tracksino.com`

## Usage

Scrape once:

```bash
python3 scraper.py
```

Scrape repeatedly, every 5 minutes, until you press Ctrl+C:

```bash
python3 scraper.py --watch 300
```

Save output to a different folder:

```bash
python3 scraper.py --out my_data
```

| Option | Default | Description |
| --- | --- | --- |
| `--out DIR` | `data` | Folder where output files are written |
| `--watch SECONDS` | off | Repeat the scrape every N seconds (minimum 60) |

Example console output:

```
[2026-11-30T14-03-42Z] 1843 spins in last 24h; 9 new best-multiplier rows
           1:  679 spins, avg x1.47, last hit 0 spins ago
           2:  465 spins, avg x3.13, last hit 1 spins ago
           5:  245 spins, avg x6.37, last hit 5 spins ago
          10:  153 spins, avg x10.46, last hit 8 spins ago
   Cash Hunt:   67 spins, avg x26.24, last hit 34 spins ago
    Pachinko:   67 spins, avg x20.27, last hit 51 spins ago
   Coin Flip:  139 spins, avg x9.21, last hit 30 spins ago
  Crazy Time:   28 spins, avg x41.25, last hit 75 spins ago
```

## Output files

Each run adds rows to the CSV files, so running with `--watch` builds up a history over time.

| File | Contents |
| --- | --- |
| `data/segments.csv` | For each segment (1, 2, 5, 10, Cash Hunt, Pachinko, Coin Flip, Crazy Time): number of hits in the last 24h, average multiplier, and spins since it last hit |
| `data/top_slot.csv` | For each segment: how often the top slot landed on it and how often it matched the wheel result |
| `data/best_multipliers.csv` | The biggest bonus-game wins (round ID, time, game, result code, multiplier), listed once per round ID even across repeated runs. The site provides no Pachinko list. |
| `data/snapshots/<timestamp>.json` | The full raw 24-hour stats from each run |

### Columns in `segments.csv`

| Column | Meaning |
| --- | --- |
| `scraped_at` | When the scraper ran (UTC) |
| `window_from`, `window_to` | The 24-hour window the stats cover (UTC) |
| `total_spins` | Total wheel spins in that window |
| `segment` | Wheel segment name |
| `num_spins` | Times the segment hit in the window |
| `avg_multiplier` | Average payout multiplier for that segment, including top-slot boosts |
| `spins_since` | Spins since that segment last hit |

### Result codes in `best_multipliers.csv`

The `game` column is filled in from the result code:

| `result_code` | Bonus game |
| --- | --- |
| `100` | Cash Hunt |
| `200` | Pachinko |
| `300` | Coin Flip |
| `400` | Crazy Time |

The `200` code is inferred from the pattern; the other three were seen in the scraped data.

## Chart

Build an interactive chart from the latest scrape:

```bash
python3 chart.py
```

This writes `chart.html`. Open it in any browser to see hits per segment against the counts the wheel's odds predict, plus the biggest bonus wins. Hover a bar for details, or expand "Show as table" for the numbers. Run it again after each scrape to refresh it. Use `--data DIR` and `--out FILE` to change the input folder or output file.

## How it works

Tracksino builds its pages on the server with Nuxt and embeds the page data in the HTML
as JSON (`<script id="__NUXT_DATA__">`). The scraper:

1. Downloads `https://www.tracksino.com/crazytime`.
2. Finds the embedded JSON and decodes Nuxt's compact format, in which values point to other
   values by index, into normal Python dictionaries and lists.
3. Reads the `crazytime-24hours` section and writes it to the output files.

It doesn't need a browser and doesn't call tracksino's separate API.

## Limitations

- **Summary stats only.** The page gives 24-hour totals, not a spin-by-spin history. Individual spins
  would have to come from tracksino's API (`api.tracksino.com`), which isn't documented for public use.
- **May break if the site changes.** If tracksino changes how the page is built, the scraper stops with
  an error such as `__NUXT_DATA__ payload not found`, and the parsing code will need updating.
- **Polling limit.** `--watch` never runs more often than once a minute. Please keep requests light.

## Notes

- Tracksino's `robots.txt` allows all crawling (checked November 2026). Check their terms of
  use before relying on the data for anything beyond personal use.
- Every Crazy Time spin is independent and random. These stats describe what has happened.
  They can't predict future spins.
- The `data/` folder grows with every run. If you put this project in git, consider adding
  `data/` to `.gitignore`.
