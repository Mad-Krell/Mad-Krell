#!/usr/bin/env python3
"""Generate assets/s01-activity.svg from the public GitHub contribution calendar.

Why this exists: every hosted heatmap/streak service renders in its own colours and
type. ghchart hard-codes #EEEEEE empty cells and streak-stats ships its own layout,
so neither can be made to match this profile's design system. GitHub publishes the
calendar unauthenticated at /users/<name>/contributions, so we parse it and draw the
panel ourselves.

Refreshed by .github/workflows/activity.yml.
"""

from __future__ import annotations

import re
import sys
import urllib.request
from datetime import date, datetime

USER = "Mad-Krell"
OUT = "assets/s01-activity.svg"

# red ramp on dark — level 0 is a near-black cell, not light grey
LEVELS = ["#17171C", "#5C1410", "#9A1C14", "#D1241A", "#FF3A2E"]

RED = "#FF2B2B"
INK = "#0B0B0B"
PAPER = "#E9E9E3"
GREY = "#8C8C85"
CALENDAR_BACKGROUND = "#141418"

CELL, GAP = 15, 3
STEP = CELL + GAP
GRID_X, GRID_Y = 112, 236

MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
          "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def fetch(user: str) -> str:
    req = urllib.request.Request(
        f"https://github.com/users/{user}/contributions",
        headers={"User-Agent": "profile-readme-activity-builder", "Cache-Control": "no-cache"},
    )
    with urllib.request.urlopen(req, timeout=45) as r:
        return r.read().decode("utf-8", "replace")


def parse(html: str) -> list[dict]:
    """Return one record per day: row, col, date, level, count."""
    counts = {
        cid: (0 if txt.lstrip().lower().startswith("no") else int(re.match(r"[\d,]+", txt.strip()).group().replace(",", "")))
        for cid, txt in re.findall(
            r'<tool-tip[^>]*for="(contribution-day-component-\d+-\d+)"[^>]*>([^<]*)</tool-tip>', html
        )
    }

    days = []
    for td in re.findall(r"<td[^>]*class=\"ContributionCalendar-day\"[^>]*>", html):
        d = re.search(r'data-date="([\d-]+)"', td)
        lvl = re.search(r'data-level="(\d)"', td)
        cid = re.search(r'id="(contribution-day-component-(\d+)-(\d+))"', td)
        if not (d and lvl and cid):
            continue
        if cid.group(1) not in counts:
            raise SystemExit(f"missing contribution count for {d.group(1)}")
        days.append({
            "date": datetime.strptime(d.group(1), "%Y-%m-%d").date(),
            "level": int(lvl.group(1)),
            "row": int(cid.group(2)),
            "col": int(cid.group(3)),
            "count": counts[cid.group(1)],
        })
    if not days:
        raise SystemExit("no contribution cells parsed — GitHub markup may have changed")
    return sorted(days, key=lambda x: x["date"])


def stats(days: list[dict]) -> dict:
    today = date.today()
    past = [d for d in days if d["date"] <= today]

    longest = run = 0
    for d in past:
        run = run + 1 if d["count"] > 0 else 0
        longest = max(longest, run)

    # current streak: walk back from today; an empty today doesn't break it yet
    current = 0
    for i, d in enumerate(reversed(past)):
        if d["count"] > 0:
            current += 1
        elif i == 0:
            continue
        else:
            break

    return {
        "total": sum(d["count"] for d in past),
        "active": sum(1 for d in past if d["count"] > 0),
        "best": max((d["count"] for d in past), default=0),
        "current": current,
        "longest": longest,
    }


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build(days: list[dict], st: dict) -> str:
    cols = max(d["col"] for d in days) + 1
    grid_w = cols * STEP - GAP

    cells = "".join(
        f'<rect x="{GRID_X + d["col"] * STEP}" y="{GRID_Y + d["row"] * STEP}" '
        f'width="{CELL}" height="{CELL}" fill="{LEVELS[d["level"]]}" class="heatmap-cell">'
        f'<title>{d["date"]}: {d["count"]:,} contributions</title></rect>'
        for d in days
    )

    # month labels at each month's first column
    seen, months = set(), []
    for d in days:
        key = (d["date"].year, d["date"].month)
        if key not in seen and d["date"].day <= 7:
            seen.add(key)
            months.append(
                f'<text class="m lab" x="{GRID_X + d["col"] * STEP}" y="{GRID_Y - 12}">'
                f'{MONTHS[d["date"].month - 1]}</text>'
            )
    months_svg = "".join(months)

    daylabels = "".join(
        f'<text class="m lab" x="{GRID_X - 14}" y="{GRID_Y + r * STEP + 11}" text-anchor="end">{n}</text>'
        for r, n in ((1, "MON"), (3, "WED"), (5, "FRI"))
    )

    legend_x = GRID_X + grid_w - 128
    legend = "".join(
        f'<rect x="{legend_x + 34 + i * 18}" y="{GRID_Y + 7 * STEP + 10}" '
        f'width="{CELL}" height="{CELL}" fill="{c}"/>'
        for i, c in enumerate(LEVELS)
    )

    def stat(x, value, label, accent=False):
        return (
            f'<text class="g num" x="{x}" y="176" fill="{RED if accent else "#F2F2EC"}">{value}</text>'
            f'<text class="m lab" x="{x}" y="198" fill="{GREY}">{label}</text>'
        )

    blocks = (
        stat(112, f"{st['total']:,}", "CONTRIBUTIONS / 12 MO")
        + stat(392, str(st["current"]), "CURRENT STREAK", accent=True)
        + stat(632, str(st["longest"]), "LONGEST STREAK")
        + stat(872, str(st["active"]), "ACTIVE DAYS")
    )

    rules = "".join(
        f'<rect x="{x}" y="146" width="1" height="58" fill="{PAPER}" opacity=".14"/>'
        for x in (352, 592, 832)
    )

    stamp = esc(max(day["date"] for day in days if day["date"] <= date.today()).isoformat())

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="460" viewBox="0 0 1280 460" role="img" aria-label="Section 001 - Signal. {st['total']:,} contributions in the last 12 months. Current streak: {st['current']} days. Longest streak: {st['longest']} days. {st['active']} active days.">
  <title>SIGNAL &#47; 001</title>
  <desc>Contribution calendar for {USER} through {stamp}.</desc>

  <defs>
    <linearGradient id="a1d" x1="0" y1="0" x2="0.6" y2="1">
      <stop offset="0%" stop-color="#1C1C21"/><stop offset="100%" stop-color="#0B0B0B"/>
    </linearGradient>
    <linearGradient id="a1r" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#FF3A2E"/><stop offset="100%" stop-color="#C4150F"/>
    </linearGradient>
    <filter id="a1g" x="0" y="0" width="100%" height="100%">
      <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" stitchTiles="stitch" result="n"/>
      <feColorMatrix in="n" type="saturate" values="0"/>
    </filter>
    <pattern id="a1gP" width="140" height="140" patternUnits="userSpaceOnUse">
      <rect width="140" height="140" filter="url(#a1g)"/>
    </pattern>
    <!-- chamfer: top-left + top-right -->
    <clipPath id="a1c"><path d="M84,30 H1116 L1160,74 V430 H40 V74 Z"/></clipPath>
    <style>
      .m {{ font-family: ui-monospace,SFMono-Regular,"SF Mono",Menlo,Consolas,"DejaVu Sans Mono",monospace; }}
      .g {{ font-family: "Helvetica Neue",Helvetica,Arial,"Segoe UI",sans-serif; }}
      .t   {{ font-size: 10px; letter-spacing: 2.4px; font-weight: 700; }}
      .lab {{ font-size: 9px; letter-spacing: 1.8px; fill: {GREY}; }}
      .num {{ font-size: 40px; font-weight: 700; }}
      .live {{ animation: lv 2.6s ease-in-out infinite; }}
      @keyframes lv {{ 0%,100%{{opacity:1}} 50%{{opacity:.4}} }}
      @media (prefers-reduced-motion: reduce) {{ .live {{ animation:none }} }}
    </style>
  </defs>

  <rect width="1280" height="460" fill="{INK}"/>

  <g clip-path="url(#a1c)">
    <rect x="40" y="30" width="1120" height="400" fill="url(#a1d)"/>
    <rect x="40" y="30" width="1120" height="400" fill="url(#a1gP)" opacity=".16"/>

    <!-- red index block, top-left chamfer -->
    <path d="M84,30 H200 L168,74 H40 V74 Z" fill="url(#a1r)"/>
    <text class="g" x="120" y="64" font-size="30" font-weight="700" fill="{INK}">01</text>

    <text class="m t" x="236" y="58" fill="{PAPER}">SIGNAL</text>
    <rect x="236" y="66" width="26" height="3" fill="{RED}"/>
    <text class="g" x="236" y="104" font-size="30" font-weight="700" fill="#F2F2EC">Signal&#8201;/&#8201;001</text>

    <circle class="live" cx="1000" cy="54" r="4" fill="{RED}"/>
    <text class="m lab" x="1014" y="58">5 MIN CHECKS</text>
    <text class="m lab" x="1120" y="86" text-anchor="end">THROUGH {stamp}</text>

    <rect x="40" y="126" width="1120" height="1" fill="{PAPER}" opacity=".14"/>

    {blocks}
    {rules}

    <rect x="40" y="214" width="1120" height="216" fill="{CALENDAR_BACKGROUND}"/>
    <rect x="40" y="214" width="1120" height="216" fill="url(#a1gP)" opacity=".10"/>
    <rect x="40" y="214" width="1120" height="1" fill="{PAPER}" opacity=".14"/>

    {months_svg}
    {daylabels}
    {cells}

    <text class="m lab" x="{legend_x}" y="{GRID_Y + 7 * STEP + 22}">LESS</text>
    {legend}
    <text class="m lab" x="{legend_x + 34 + 5 * 18 + 6}" y="{GRID_Y + 7 * STEP + 22}">MORE</text>
  </g>

  <path d="M84,30 H1116 L1160,74 V430 H40 V74 Z" fill="none" stroke="{RED}" stroke-opacity=".28"/>
</svg>
'''


def main() -> int:
    days = parse(fetch(USER))
    st = stats(days)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(build(days, st))
    print(f"{OUT}: {st['total']:,} contributions, current {st['current']}, "
          f"longest {st['longest']}, active {st['active']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
