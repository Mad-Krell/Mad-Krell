"""Join the profile artwork into one responsive, self-contained SVG."""

import re
from xml.etree import ElementTree as ET


NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)
WIDTH = 1200
LEFT, RIGHT, TOP = 40, 1160, 20
BANDS = (
    ("header.svg", "hcard", 30, 380),
    ("s01-activity.svg", "a1c", 30, 400),
    ("s02-index.svg", "g2c", 30, 380),
    ("s03-stack.svg", "g3c", 30, 380),
    ("s04-work.svg", "g4c", 30, 380),
    ("s05-marks.svg", "g5c", 30, 240),
    ("s06-contact.svg", "g6c", 20, 90),
)
CONTACTS = (
    ("btn-web.svg", "bwc"),
    ("btn-discord.svg", "bdc"),
    ("btn-mail.svg", "bmc"),
)
ARTWORK = tuple(name for name, *_ in BANDS) + tuple(name for name, _ in CONTACTS) + ("footer.svg",)
BUTTON_LEFT, BUTTON_WIDTH, BUTTON_GUTTER, BUTTONS_HEIGHT = 118, 300, 32, 104
BUTTONS_TOP = TOP + sum(band[3] for band in BANDS)
BUTTONS_BACKGROUND = "#131316"
FOOTER_HEIGHT = 106


def tag(name):
    return f"{{{NS}}}{name}"


def add(parent, name, **attrs):
    return ET.SubElement(parent, tag(name), {attr: str(value) for attr, value in attrs.items()})


def rect(node, x, y, width, height, **attrs):
    return add(node, "rect", x=x, y=y, width=width, height=height, **attrs)


def artwork(svg, key, clip, defs, keep_clip=False):
    source = ET.fromstring(svg)
    group = source.find(f".//*[@clip-path='url(#{clip})']")
    if group is None:
        raise ValueError(f"missing clip {clip} in {key}")
    if not keep_clip:
        del group.attrib["clip-path"]

    # Individual artwork used independent CSS scopes and some reused names.
    prefix = key.removesuffix(".svg")
    for node in group.iter():
        if "class" in node.attrib:
            classes = node.attrib["class"].split()
            node.set("class", " ".join(
                name if name == "heatmap-cell" else f"{prefix}-{name}" for name in classes
            ))
    for node in source.find(tag("defs")):
        if node.tag == tag("style"):
            css = node.text or ""
            names = re.findall(r"@keyframes\s+([\w-]+)", css)
            for name in names:
                css = re.sub(rf"(?<![\w.-]){re.escape(name)}(?![\w-])", f"{prefix}-{name}", css)
            node.text = re.sub(r"\.([A-Za-z_][\w-]*)", rf".{prefix}-\1", css)
        defs.append(node)
    return group


def build_panel(sources, links):
    bottom = BUTTONS_TOP + BUTTONS_HEIGHT + FOOTER_HEIGHT
    height = bottom + TOP
    outline = (
        f"M68,{TOP} H1132 L{RIGHT},48 V{bottom - 28} L1132,{bottom} "
        f"H68 L{LEFT},{bottom - 28} V48 Z"
    )
    root = ET.Element(tag("svg"), width=str(WIDTH), height=str(height),
                      viewBox=f"0 0 {WIDTH} {height}", role="group",
                      attrib={"aria-labelledby": "profile-title profile-desc"})
    add(root, "title", id="profile-title").text = "Mad Krell — Profile"
    add(root, "desc", id="profile-desc").text = " ".join(
        ET.fromstring(sources[name]).attrib["aria-label"]
        for name in ARTWORK if not name.startswith("btn-")
    )
    defs = add(root, "defs")
    clip = add(defs, "clipPath", id="profile-outline")
    add(clip, "path", d=outline)
    add(defs, "style").text = """
:root { width:100%; height:auto; max-width:1200px; margin-inline:auto; display:block; background:#0B0B0B }
.band-glow,.button-focus { opacity:0; pointer-events:none; transition:opacity .18s ease-out }
.profile-band:hover > .band-glow { opacity:.11 }
.heatmap-cell:hover { stroke:#FFE6E6; stroke-width:1.5 }
.contact-button { cursor:pointer }
.contact-button:hover > .button-focus,.contact-button:focus-visible > .button-focus { opacity:1 }
.frame { pointer-events:none }
@media (prefers-reduced-motion:reduce) {
  .band-glow,.button-focus { transition:none }
}
"""
    rect(root, 0, 0, WIDTH, height, fill="#0B0B0B")
    canvas = add(root, "g", **{"clip-path": "url(#profile-outline)"})
    y = TOP
    for name, clip_id, original_y, band_height in BANDS:
        band = add(canvas, "g", id=name.removesuffix(".svg"), **{"class": "profile-band"})
        body = add(band, "g", transform=f"translate(0 {y - original_y})")
        body.append(artwork(sources[name], name, clip_id, defs))
        rect(band, LEFT, y, RIGHT - LEFT, band_height, fill="#FF2B2B", **{"class": "band-glow"})
        if y > TOP:
            rect(canvas, LEFT, y, RIGHT - LEFT, 1, fill="#F2F2EC", opacity=".22")
        y += band_height

    rect(canvas, LEFT, y, RIGHT - LEFT, BUTTONS_HEIGHT, fill=BUTTONS_BACKGROUND)
    for index, (name, clip_id) in enumerate(CONTACTS):
        x, top = BUTTON_LEFT + index * (BUTTON_WIDTH + BUTTON_GUTTER), y + 12
        button = add(canvas, "a", href=links[name], **{"class": "contact-button"})
        add(button, "title").text = ET.fromstring(sources[name]).attrib["aria-label"]
        shape = add(button, "g", transform=f"translate({x} {top})")
        shape.append(artwork(sources[name], name, clip_id, defs, keep_clip=True))
        add(button, "path", d=f"M{x},{top} h300 v56 l-24,24 h-276 Z",
            fill="#FFFFFF", **{"fill-opacity": ".12", "stroke": "#FF5656",
                              "stroke-width": "3", "class": "button-focus"})
    y += BUTTONS_HEIGHT

    footer = add(canvas, "g", transform=f"translate(0 {y - 22})")
    footer.append(artwork(sources["footer.svg"], "footer.svg", "fc", defs))
    rect(canvas, LEFT, y, RIGHT - LEFT, 1, fill="#F2F2EC", opacity=".22")
    add(root, "path", d=outline, fill="none", stroke="#FF2B2B",
        **{"stroke-opacity": ".48", "stroke-width": "1.5", "class": "frame"})
    ids = [node.attrib["id"] for node in root.iter() if "id" in node.attrib]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate IDs in combined SVG")
    ET.indent(root)
    return ET.tostring(root, encoding="unicode") + "\n"
