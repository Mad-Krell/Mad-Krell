"""Refresh the profile's SVG content and links from its public sources."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
from html import escape, unescape
from importlib import import_module
import json
import os
from pathlib import Path
import re
from textwrap import shorten, wrap
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from build_panel import ARTWORK, build_panel

activity = import_module("build-activity")
USER = activity.USER
ROOT = Path(__file__).resolve().parents[1]
SITE_API = "https://api.madkrell.xyz/api"
SEPARATOR = " / "
BADGE_ORDER = ("pull-shark", "pair-extraordinaire", "public-sponsor", "quickdraw", "yolo")
CONTACT_LABELS = {"btn-web.svg": "Website", "btn-discord.svg": "Discord", "btn-mail.svg": "Email"}
START, END = "<!-- profile:begin -->", "<!-- profile:end -->"


def request(url):
    headers = {"User-Agent": "madkrell-profile-refresh", "Cache-Control": "no-cache"}
    if urlsplit(url).hostname == "api.github.com" and os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    with urlopen(Request(url, headers=headers), timeout=18) as response:
        return response.read().decode("utf-8")


def site(path):
    result = json.loads(request(f"{SITE_API}/{path}"))
    if not result["ok"] or not isinstance(result["data"], list):
        raise ValueError(f"invalid response for {path}")
    return result["data"]


def achievements():
    page = request(f"https://github.com/{USER}?tab=achievements")
    badges = {}
    links = re.findall(r'<a [^>]*\?achievement=([\w-]+)[^>]*>(.*?)</a>', page, re.S)
    for slug, body in links:
        name = re.search(r'alt="Achievement: ([^"]+)"', body)
        tier = re.search(r'achievement-tier-label[^>]*>\s*x(\d+)', body)
        if name:
            badges.setdefault(slug, (unescape(name[1]), int(tier[1]) if tier else 1))
    if not badges:
        raise ValueError("GitHub's achievements could not be read")
    return badges


def update_svg(name, fields, label):
    svg = (ROOT / "assets" / name).read_text(encoding="utf-8")
    for (x, y), value in fields.items():
        pattern = rf'(<text\b(?=[^>]*\bx="{x}")(?=[^>]*\by="{y}")[^>]*>)[^<]*(</text>)'
        svg, count = re.subn(pattern, lambda m: m[1] + escape(value, quote=False) + m[2], svg)
        if count != 1:
            raise ValueError(f"expected one text field at {x},{y} in {name}")
    svg = re.sub(r'aria-label="[^"]*"', lambda _: f'aria-label="{escape(label, quote=True)}"', svg, count=1)
    return svg


def usable_url(url):
    if isinstance(url, str) and url.startswith(("http://", "https://")):
        return url if urlsplit(url).hostname else None
    return None


def compact(value, width):
    return shorten(" ".join((value or "").split()), width=width, placeholder="…")


def render_profile(profile, year):
    bio = [line.strip().removeprefix("- ").strip() for line in (profile["bio"] or "").splitlines() if line.strip()]
    name = profile["name"] or USER
    summary = ". ".join(item.rstrip(".") for item in bio)
    lines = wrap(compact(summary, 140), width=72)[:2]
    headline = dict(zip(((78, 378), (78, 394)), (lines + ["", ""])[:2]))
    headline[1016, 56] = year
    headline[212, 52] = compact(name.upper(), 26)

    index = dict(zip(((572, y) for y in (126, 200, 274, 348)), (bio + [""] * 4)[:4]))
    index = {point: compact(text, 54) for point, text in index.items()}
    index[78, 256] = compact(name.upper(), 27)
    index[78, 272] = compact((profile["location"] or "").upper(), 26)
    index[1120, 72] = year
    index[78, 186] = "GitHub profile"
    index[78, 202] = "Bio and location"
    return {
        "header.svg": update_svg("header.svg", headline, f"{name} — Profile 001. {summary}"),
        "s02-index.svg": update_svg("s02-index.svg", index, f"Section 002 — Index. {summary}"),
        "footer.svg": update_svg("footer.svg", {(1084, 78): year, (196, 62): compact(name.upper(), 27)}, f"{name} — end of file, {year}."),
    }


def render_work(missions, projects, host):
    scripts = next((item for item in missions if item["name"].casefold() == "al scripts"), None)
    published = [item for item in projects if item.get("published")]
    rows = [(host, "Personal site and works archive.", "React / Vite", "LIVE")]
    if scripts:
        rows.append((scripts["name"], scripts["description"], scripts["tags"], scripts["status"]))
    for project in published:
        rows.append((project["name"], project["description"], project["tech"], project["status"]))
    rows = rows[:3]
    fields = {(1120, 60): f"SELECTED — {len(rows)}"}
    labels = []
    for index, (title, description, tech, status) in enumerate(rows):
        offset = index * 100
        tags = SEPARATOR.join(tag.strip() for tag in re.split(r"[,/]", tech or "") if tag.strip())
        fields[92, 176 + offset] = f"{index + 1:02}"
        fields[186, 162 + offset] = compact(title, 32)
        fields[186, 184 + offset] = compact(description, 65)
        fields[648, 170 + offset] = compact(tags, 38)
        status_label = (status or "").upper().removesuffix(" PHASE")
        fields[983, 168 + offset] = compact("LIVE" if status_label == "OPERATIONAL" else status_label, 13)
        labels.append(f"{title}: {description} {status or ''}.")
    for index in range(len(rows), 3):
        for x, y in ((92, 176), (186, 162), (186, 184), (648, 170), (983, 168)):
            fields[x, y + index * 100] = ""
    return update_svg("s04-work.svg", fields, "Section 004 — Work. " + " ".join(labels))


def render_marks(badges):
    ordered = [badges[slug] for slug in BADGE_ORDER if slug in badges]
    ordered += [badge for slug, badge in badges.items() if slug not in BADGE_ORDER]
    fields = {}
    for index, x in enumerate((152, 376, 600, 824, 1048)):
        name, tier = (ordered + [("", 0)] * 5)[index]
        lines = name.upper().split(" ", 1)
        fields[x, 208] = f"×{tier}" if tier else ""
        fields[x, 234] = compact(lines[0], 18)
        if x != 1048:
            fields[x, 248] = compact(lines[1], 18) if len(lines) > 1 else ""
    remaining = len(ordered) - 5
    fields[1120, 66] = f"+{remaining} MORE ON GITHUB" if remaining > 0 else "EARNED · VERIFIABLE ON PROFILE"
    label = ", ".join(f"{name} ×{tier}" if tier > 1 else name for name, tier in ordered)
    return update_svg("s05-marks.svg", fields, f"Section 005 — Marks. GitHub achievements: {label}.")


def render_readme(readme, sources, panel, links):
    version = sha256(panel.encode("utf-8")).hexdigest()[:12]
    interactive = f"https://raw.githubusercontent.com/{USER}/{USER}/main/assets/profile.svg?v={version}"
    activity_label = ElementTree.fromstring(sources["s01-activity.svg"]).attrib["aria-label"]
    tooltip = escape(activity_label.partition(". ")[2] or activity_label, quote=True)
    contacts = " · ".join(
        f'<a href="{escape(links[name], quote=True)}">{label}</a>'
        for name, label in CONTACT_LABELS.items()
    )
    screen_reader_copy = "\n".join(
        f'<p>{escape(ElementTree.fromstring(sources[name]).attrib["aria-label"])}</p>'
        for name in ARTWORK if not name.startswith("btn-")
    )
    content = f"""<div align="center">

<a href="{interactive}"><img src="assets/profile.svg?v={version}" alt="Mad Krell’s profile. Open the interactive panel." title="{tooltip}" width="100%" /></a>

<a href="{interactive}">Open interactive panel</a> · {contacts}

</div>

<details>
<summary>Profile text</summary>

{screen_reader_copy}

</details>"""
    begin = readme.index(START) + len(START)
    end = readme.index(END, begin)
    return readme[:begin] + f"\n\n{content}\n\n" + readme[end:]


def main():
    config = json.loads((ROOT / "profile-data.json").read_text(encoding="utf-8"))
    year = str(date.today().year)
    svg = {}
    readme_path = ROOT / "README.md"
    readme = readme_path.read_text(encoding="utf-8")
    links = {
        name: unescape(re.search(rf'<a href="([^"]+)">{label}</a>', readme)[1])
        for name, label in CONTACT_LABELS.items()
    }
    sources = {
        "activity": lambda: activity.parse(activity.fetch(USER)),
        "profile": lambda: json.loads(request(f"https://api.github.com/users/{USER}")),
        "achievements": achievements,
        "work": lambda: (site("missions"), site("projects")),
        "contacts": lambda: site("socials"),
    }
    data = {}
    with ThreadPoolExecutor(max_workers=len(sources)) as pool:
        requests = {name: pool.submit(read) for name, read in sources.items()}
        for name, result in requests.items():
            try:
                data[name] = result.result()
            except (Exception, SystemExit) as exc:
                print(f"::warning::Could not refresh {name}. Keeping the published value. ({type(exc).__name__})")

    if "activity" in data:
        days = data["activity"]
        svg["s01-activity.svg"] = activity.build(days, activity.stats(days))
    if "profile" in data:
        svg.update(render_profile(data["profile"], year))
    if "achievements" in data:
        svg["s05-marks.svg"] = render_marks(data["achievements"])

    blog = data.get("profile", {}).get("blog")
    if blog and "://" not in blog:
        blog = f"https://{blog}"
    website = usable_url(blog)
    host = urlsplit(website).hostname if website else "madkrell.xyz"
    if website:
        links["btn-web.svg"] = website
        svg["btn-web.svg"] = update_svg("btn-web.svg", {(30, 60): compact(host.upper(), 26)}, f"Website — {host}")
    if "work" in data:
        svg["s04-work.svg"] = render_work(*data["work"], host)

    if "contacts" in data:
        active = [link for link in data["contacts"] if link["active"]]
        email = next((link["url"] for link in active if link["platform"].lower() == "email" and link["url"].startswith("mailto:")), None)
        channels = [
            link for link in active
            if link["platform"].lower().startswith("discord")
            and usable_url(link["url"])
            and urlsplit(link["url"]).hostname in {"discord.gg", "discord.com"}
        ]
        discord = next((link for link in channels if "al scripts" in link["platform"].lower()), next(iter(channels), None))
        links["btn-mail.svg"] = email or f"https://{host}/contact"
        links["btn-discord.svg"] = discord["url"] if discord else f"https://{host}/contact"
        channel = discord["handle"] if discord else "Contact channels"
        svg["btn-discord.svg"] = update_svg("btn-discord.svg", {(30, 60): compact(channel.upper(), 26)}, f"Discord — {channel}")

    stack = config["stack"]
    groups = ("Core", "Interface", "Backend", "FiveM", "Ops")
    stack_fields = {(268, y): SEPARATOR.join(stack[group]) for y, group in zip((172, 220, 268, 316, 364), groups)}
    stack_label = ". ".join(f"{group}: {', '.join(stack[group])}" for group in groups)
    svg["s03-stack.svg"] = update_svg("s03-stack.svg", stack_fields, f"Section 003 — Stack. {stack_label}.")

    contact = config["contact"]
    svg["s06-contact.svg"] = update_svg(
        "s06-contact.svg", {(420, 60): contact[0].upper(), (420, 76): contact[1].upper()},
        "Section 006 — Contact. " + " ".join(contact),
    )

    sources = {
        name: svg[name] if name in svg else (ROOT / "assets" / name).read_text(encoding="utf-8")
        for name in ARTWORK
    }
    panel = build_panel(sources, links)
    readme = render_readme(readme, sources, panel, links)
    svg["profile.svg"] = panel
    for name, body in svg.items():
        (ROOT / "assets" / name).write_text(body, encoding="utf-8", newline="\n")
    readme_path.write_text(readme, encoding="utf-8", newline="\n")
    print("Refreshed sources: " + ", ".join(data))


if __name__ == "__main__":
    main()
