"""Render a continuous GitHub README panel with native hover and contact links."""

from datetime import date
from hashlib import sha256
from html import escape
from xml.etree import ElementTree as ET

from build_panel import (
    BANDS, BUTTON_GUTTER, BUTTON_LEFT, BUTTON_WIDTH, BUTTONS_BACKGROUND,
    BUTTONS_HEIGHT, BUTTONS_TOP, CONTACTS, LEFT, RIGHT, TOP, WIDTH, add, artwork, rect, tag,
)


CALENDAR_ANCHOR = "#red-heatmap"
# GitHub's preformatted lines have a 17.25px minimum at the default size.
ROW_HEIGHT = 18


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


def grain(svg, x, y, width, height):
    defs = add(svg, "defs")
    texture = add(defs, "filter", id="calendar-noise", x=0, y=0, width=1, height=1)
    add(texture, "feTurbulence", type="fractalNoise", baseFrequency=".9", numOctaves=2,
        stitchTiles="stitch", result="noise")
    add(texture, "feColorMatrix", type="saturate", values=0, **{"in": "noise"})
    pattern = add(defs, "pattern", id="calendar-grain", width=42, height=42, patternUnits="userSpaceOnUse")
    rect(pattern, 0, 0, 42, 42, filter="url(#calendar-noise)")
    rect(svg, x, y, width, height, fill="url(#calendar-grain)", opacity=".10")


def strip(first, end, color, *, height=ROW_HEIGHT, responsive=False):
    # The small intrinsic width lets GitHub's max-height cap each row at the
    # same height while the HTML width scales all pieces with the artwork.
    natural_width = end - first if responsive else 1
    svg = ET.Element(tag("svg"), width=str(natural_width), height=str(height),
                      viewBox=f"{first} 0 {end - first} {height}", preserveAspectRatio="none")
    rect(svg, 0, 0, WIDTH, height, fill="#0B0B0B")
    rect(svg, LEFT, 0, RIGHT - LEFT, height, fill=color)
    if not responsive:
        grain(svg, LEFT, 0, RIGHT - LEFT, height)
    for x in (LEFT, RIGHT):
        add(svg, "path", d=f"M{x},0 V{height}", stroke="#FF2B2B",
            **{"stroke-width": "1.5", "stroke-opacity": ".48"})
    return svg


def label(svg, text, x, align="start"):
    add(svg, "text", x=x, y=ROW_HEIGHT // 2 + 3, fill="#A6A6A2", **{
        "text-anchor": align, "font-size": "10.5", "font-family": "monospace",
    }).text = text


def svg_source(svg):
    return ET.tostring(svg, encoding="unicode") + "\n"


def render_github_panel(panel, sources, links, activity):
    """Return a continuous README panel and its generated graphics."""
    chart = ET.fromstring(sources["s01-activity.svg"])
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
    grid_end = activity.GRID_X + (max_col + 1) * activity.STEP
    background = activity.CALENDAR_BACKGROUND
    month_row = strip(0, WIDTH, background)
    seen_months = set()
    for (column, _), (day, _, _) in sorted(cells.items()):
        key = (day.year, day.month)
        if day.day <= 7 and key not in seen_months:
            seen_months.add(key)
            x = activity.GRID_X + column * activity.STEP
            label(month_row, day.strftime("%b").upper(), min(x, RIGHT - 24))

    legend = strip(0, WIDTH, background)
    legend_start = grid_end - 125
    label(legend, "LESS", legend_start - 8, "end")
    label(legend, "MORE", legend_start + len(activity.LEVELS) * 18 + 8)
    for index, color in enumerate(activity.LEVELS):
        rect(legend, legend_start + index * 18, (ROW_HEIGHT - 10) // 2, 14, 10, fill=color)

    activity_start = TOP + BANDS[0][3]
    activity_end = activity_start + BANDS[1][3]
    stats_end = activity_start + activity.GRID_Y - BANDS[1][2] - 21
    full_height = int(ET.fromstring(panel).attrib["height"])
    assets = {
        "profile-lead.svg": slice_panel(panel, 0, stats_end),
        "profile-content.svg": slice_panel(panel, activity_end, BUTTONS_TOP),
        "profile-footer.svg": slice_panel(panel, BUTTONS_TOP + BUTTONS_HEIGHT, full_height),
        "signal-months.svg": svg_source(month_row),
        "signal-legend.svg": svg_source(legend),
        "signal-right.svg": svg_source(strip(grid_end, WIDTH, background)),
    }
    weekdays = ("plain", "mon", "plain", "wed", "plain", "fri", "plain")
    for day in dict.fromkeys(weekdays):
        side = strip(0, activity.GRID_X, background)
        if day != "plain":
            label(side, day.upper(), activity.GRID_X - 10, "end")
        assets[f"signal-left-{day}.svg"] = svg_source(side)
    for level, color in zip((*range(len(activity.LEVELS)), "empty"), (*activity.LEVELS, None)):
        step = activity.STEP
        tile = ET.Element(tag("svg"), width="1", height=str(ROW_HEIGHT),
                          viewBox=f"0 0 {step} {step}")
        rect(tile, -60, -60, step + 120, step + 120, fill=background)
        grain(tile, -60, -60, step + 120, step + 120)
        if color:
            inset = activity.GAP / 2
            rect(tile, inset, inset, activity.CELL, activity.CELL, fill=color)
        assets[f"signal-tile-{level}.svg"] = svg_source(tile)

    def image(name, alt="", title=None, **attrs):
        attributes = " ".join(f'{key}="{value}"' for key, value in attrs.items())
        tooltip = f' title="{escape(title, quote=True)}"' if title else ""
        return f'<img src="{asset_url(name, assets[name])}" alt="{escape(alt, quote=True)}"{tooltip} align="top" {attributes} />'

    def piece(name, width, description=None):
        size = f"{width / WIDTH:.8%}"
        img = image(name, description or "", description, width=size, height=ROW_HEIGHT)
        return f'<a href="{CALENDAR_ANCHOR}" tabindex="-1">{img}</a>'

    months = image("signal-months.svg", "Contribution calendar months", width="100%", height=ROW_HEIGHT)
    lines = [f'<a id="red-heatmap" href="{CALENDAR_ANCHOR}" tabindex="-1">{months}</a>']
    for row, day in enumerate(weekdays):
        tiles = [piece(f"signal-left-{day}.svg", activity.GRID_X)]
        for column in range(max_col + 1):
            cell = cells.get((column, row))
            level, description = (cell[1], cell[2]) if cell else ("empty", None)
            tiles.append(piece(f"signal-tile-{level}.svg", activity.STEP, description))
        tiles.append(piece("signal-right.svg", WIDTH - grid_end))
        lines.append("".join(tiles))
    lines.append(piece("signal-legend.svg", WIDTH))
    top = image("profile-lead.svg", "Mad Krell profile and contribution totals", width="100%")
    body = image("profile-content.svg", "Bio, stack, work, achievements, and contact", width="100%")
    footer = image("profile-footer.svg", "Mad Krell footer", width="100%")
    contacts = render_contacts(sources, links, assets, image)
    return "\n".join((top, *lines, body, contacts, footer)), assets


def render_contacts(sources, links, assets, image):
    def contact_strip(first, end):
        return strip(first, end, BUTTONS_BACKGROUND, height=BUTTONS_HEIGHT, responsive=True)

    def spacer(name, first, end):
        assets[name] = svg_source(contact_strip(first, end))
        img = image(name, width=f"{(end - first) / WIDTH:.8%}")
        return f'<a href="#profile-contacts" tabindex="-1">{img}</a>'

    left_edge = spacer("contact-left.svg", 0, BUTTON_LEFT)
    gutter_start = BUTTON_LEFT + BUTTON_WIDTH
    gutter = spacer("contact-gutter.svg", gutter_start, gutter_start + BUTTON_GUTTER)
    buttons = []
    for index, (name, clip_id) in enumerate(CONTACTS):
        x = BUTTON_LEFT + index * (BUTTON_WIDTH + BUTTON_GUTTER)
        asset = contact_strip(x, x + BUTTON_WIDTH)
        group = add(asset, "g", transform=f"translate({x} 12)")
        group.append(artwork(sources[name], name, clip_id, add(asset, "defs"), keep_clip=True))
        svg_name = name.replace("btn-", "contact-")
        assets[svg_name] = svg_source(asset)
        alt = ET.fromstring(sources[name]).attrib["aria-label"]
        img = image(svg_name, alt, width=f"{BUTTON_WIDTH / WIDTH:.8%}")
        buttons.append(f'<a href="{escape(links[name], quote=True)}">{img}</a>')
    right_edge = spacer("contact-right.svg", x + BUTTON_WIDTH, WIDTH)
    return f'<span id="profile-contacts">{left_edge}{gutter.join(buttons)}{right_edge}</span>'
