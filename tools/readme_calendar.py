"""Render the contribution calendar as native GitHub README hover targets."""

from datetime import date
from hashlib import sha256
from html import escape
from xml.etree import ElementTree as ET

from build_panel import BANDS, TOP, WIDTH, add, rect, tag


CALENDAR_ANCHOR = "#red-heatmap"
CELL_SIZE = 10
LABEL_WIDTH = 30


def asset_url(name, body):
    version = sha256(body.encode("utf-8")).hexdigest()[:12]
    return f"assets/{name}?v={version}"


def slice_panel(body, first, last):
    svg = ET.fromstring(body)
    svg.set("viewBox", f"0 {first} {WIDTH} {last - first}")
    svg.set("height", str(last - first))
    canvas = svg.find(f"./{tag('g')}[@clip-path='url(#profile-outline)']")
    top = TOP
    for name, _, _, height in BANDS:
        band = canvas.find(f"./{tag('g')}[@id='{name.removesuffix('.svg')}']")
        if top >= last or top + height <= first:
            canvas.remove(band)
        elif name == "s01-activity.svg":
            for group in band.iter():
                for node in list(group):
                    if node.get("class") == "heatmap-cell":
                        group.remove(node)
        top += height
    return ET.tostring(svg, encoding="unicode") + "\n"


def svg_image(width, height):
    return ET.Element(tag("svg"), width=str(width), height=str(height),
                      viewBox=f"0 0 {width} {height}")


def svg_source(svg):
    return ET.tostring(svg, encoding="unicode") + "\n"


def render_calendar(panel, activity_svg, activity):
    """Return a continuous README panel and its generated graphics."""
    chart = ET.fromstring(activity_svg)
    cells = {}
    for node in chart.iter(tag("rect")):
        if node.get("class") != "heatmap-cell":
            continue
        column = (int(node.attrib["x"]) - activity.GRID_X) // activity.STEP
        row = (int(node.attrib["y"]) - activity.GRID_Y) // activity.STEP
        iso_day, _, count = node.findtext(tag("title")).partition(": ")
        day = date.fromisoformat(iso_day)
        if count == "1 contributions":
            count = "1 contribution"
        tooltip = f"{day:%b} {day.day}, {day:%Y} — {count}"
        level = activity.LEVELS.index(node.attrib["fill"])
        cells[column, row] = (day, level, tooltip)
    if not cells:
        raise ValueError("The activity SVG has no contribution calendar cells.")

    max_col = max(column for column, _ in cells)
    calendar_width = LABEL_WIDTH + (max_col + 1) * CELL_SIZE
    month_row = svg_image(calendar_width, 15)
    seen_months = set()
    for (column, _), (day, _, _) in sorted(cells.items()):
        key = (day.year, day.month)
        if day.day <= 7 and key not in seen_months:
            seen_months.add(key)
            x = LABEL_WIDTH + column * CELL_SIZE
            add(month_row, "text", x=min(x, calendar_width - 18), y=11, fill="#8C8C85",
                **{"font-size": 9, "font-family": "monospace"}).text = day.strftime("%b")

    activity_start = TOP + BANDS[0][3]
    activity_end = activity_start + BANDS[1][3]
    stats_end = activity_start + activity.GRID_Y - BANDS[1][2] - 22
    full_height = int(ET.fromstring(panel).attrib["height"])
    assets = {
        "profile-top.svg": slice_panel(panel, 0, stats_end),
        "profile-bottom.svg": slice_panel(panel, activity_end, full_height),
        "heatmap-months.svg": svg_source(month_row),
        "heatmap-empty.svg": svg_source(svg_image(CELL_SIZE, CELL_SIZE)),
    }
    for level, color in enumerate(activity.LEVELS):
        tile = svg_image(CELL_SIZE, CELL_SIZE)
        rect(tile, 1, 1, CELL_SIZE - 2, CELL_SIZE - 2, fill=color)
        assets[f"heatmap-{level}.svg"] = svg_source(tile)

    def image(name, alt="", title=None, **attrs):
        attributes = " ".join(f'{key}="{value}"' for key, value in attrs.items())
        tooltip = f' title="{escape(title, quote=True)}"' if title else ""
        return f'<img src="{asset_url(name, assets[name])}" alt="{escape(alt, quote=True)}"{tooltip} {attributes} />'

    def square(name, description=None):
        img = image(name, description or "", description, width=CELL_SIZE, height=CELL_SIZE)
        return f'<a href="{CALENDAR_ANCHOR}" tabindex="-1">{img}</a>'

    palette = "".join(square(f"heatmap-{level}.svg") for level in range(len(activity.LEVELS)))
    months = image("heatmap-months.svg", "Contribution calendar months", width=calendar_width, height=15)
    lines = [f'<a id="red-heatmap" href="{CALENDAR_ANCHOR}" tabindex="-1">{months}</a>']
    for row, label in enumerate(("", "Mon", "", "Wed", "", "Fri", "")):
        tiles = []
        for column in range(max_col + 1):
            cell = cells.get((column, row))
            tiles.append(square(f"heatmap-{cell[1]}.svg", cell[2]) if cell else square("heatmap-empty.svg"))
        lines.append(f"{label:<4}" + "".join(tiles))
    lines.append(f"Less {palette} More")
    top = image("profile-top.svg", "Mad Krell profile and contribution totals", width="100%")
    bottom = image("profile-bottom.svg", "Bio, stack, work, achievements, contact, and footer", width="100%")
    return top, "\n".join(lines), bottom, assets
