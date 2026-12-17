from datetime import date, timedelta
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET
import json
import re

GEN = Path(__file__).resolve().parent
REPO = GEN.parent
ICONS = GEN / "icons"

# GitHub's dark colourway, sampled from Kelvin's contribution graph.
BG, CELL, LINE, FG, MUTED = "#0d1117", "#151b23", "#3d444d", "#f0f6fc", "#9198a1"
G = ["#033a16", "#196c2e", "#2ea043", "#56d364"]  # contribution levels 1 to 4

# Every blue in the source artwork maps to a GitHub dark colour.
ROLE = {
    "#070e1b": BG,
    "#11243c": CELL,
    "#152b48": CELL,
    "#1d3552": LINE,
    "#edf6ff": FG,
    "#eff8ff": FG,
    "#b6cbe4": MUTED,
    "#9cbbda": MUTED,
    "#103766": G[0],  # glow behind the portrait
    "#1972fa": G[1],
    "#238aff": G[2],
    "#359bff": G[2],
    "#63caff": G[3],
    "#387fd5": G[2],
    "#245697": G[1],  # name tiles and their animation
    "#205da6": G[1],
    "#59c6ff": G[3],  # work timeline
    "#42acff": G[3],
    "#65c4ff": G[3],
    "#50afff": G[2],  # section markers, headings, metric icons
    "#419bff": G[3],
    "#87e5ff": G[2],
    "#3454be": G[1],
    "#c4dfff": G[0],
    "#9386ff": LINE,  # language share: most used is brightest
    "#174e97": G[0],
    "#167cf5": G[1],
    "#46b3ff": G[2],
    "#91ebff": G[3],  # calendar levels
}

STACK = [
    ("typescript", "TypeScript", "#409bfa"),
    ("javascript", "JavaScript", "#f7df66"),
    ("html5", "HTML", "#ff865b"),
    ("css", "CSS", "#9580ff"),
    ("react", "React", "#61dafb"),
    ("nextdotjs", "Next.js", "#edf6ff"),
    ("tailwindcss", "Tailwind", "#47cffa"),
    ("vite", "Vite", "#b58cff"),
    ("nodedotjs", "Node.js", "#81cf85"),
    ("express", "Express", "#dcecff"),
    ("mongodb", "MongoDB", "#47a248"),
    ("postgresql", "Postgres", "#79bfff"),
    ("vercel", "Vercel", "#edf6ff"),
    ("shopify", "Shopify", "#9bce59"),
    ("stripe", "Stripe", "#978fff"),
    ("resend", "Resend", "#edf6ff"),
    ("electron", "Electron", "#9feaf9"),
    ("capacitor", "Capacitor", "#56beff"),
    ("android", "Android", "#51d98e"),
    ("apple", "iOS", "#eef7ff"),
    ("pwa", "PWA", "#a887ff"),
    ("playwright", "Playwright", "#62d391"),
    ("vitest", "Vitest", "#bcda63"),
    ("git", "Git", "#ff755d"),
]

LANG_COLORS = ["#419bff", "#87e5ff", "#3454be", "#c4dfff", "#9386ff"]


def github_recolor(svg: str) -> str:
    """Recolour the blue artwork to GitHub dark. Missing colours raise KeyError."""
    stops = [tuple(bytes.fromhex(h[1:])) for h in [BG] + G]
    luma = lambda c: 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

    def tone(m: re.Match) -> str:
        y = luma(tuple(map(int, m.groups())))
        a, b = next((p for p in zip(stops, stops[1:]) if y <= luma(p[1])), stops[-2:])
        t = min(1.0, max(0.0, (y - luma(a)) / (luma(b) - luma(a))))
        return "rgb(%d,%d,%d)" % tuple(round(p + (q - p) * t) for p, q in zip(a, b))

    return re.sub(
        r"rgb\((\d+),(\d+),(\d+)\)",
        tone,
        re.sub(r"#[0-9a-f]{6}\b", lambda m: ROLE[m[0]], svg),
    )


assert github_recolor("rgb(0,0,0) rgb(255,255,255) #070e1b") == "rgb(13,17,23) rgb(86,211,100) #0d1117"


def icon(key: str, x: float, y: float, size: float, color: str) -> str:
    root = ET.parse(ICONS / f"{key}.svg").getroot()
    path = root.find("{*}path").attrib["d"]
    assert re.fullmatch(r"[MmZzLlHhVvCcSsQqTtAa0-9eE .,\-]+", path), key
    return f'<path transform="translate({x} {y}) scale({size/24:.5f})" fill="{color}" d="{path}"/>'


def label(x: float, y: float, t: object, kind: str = "", anchor: str = "start") -> str:
    return f'<text x="{x}" y="{y}" class="{kind}" text-anchor="{anchor}">{escape(str(t))}</text>'


def box(x: float, y: float, w: float, h: float, c: str, rx: float = 2) -> str:
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{c}"/>'


def reveal(t: float) -> str:
    return f'<g class="on" style="--at:{t:.2f}s">'


def heading(x: float, y: float, t: str) -> str:
    return box(x, y - 12, 11, 11, "#42acff", 1) + label(x + 23, y, t, "hot")


def line(y: float) -> str:
    return f'<path stroke="#1d3552" d="M36 {y}H924"/>'


def compute_language_parts(languages: dict[str, int]) -> tuple[list[tuple[str, int]], list[int], int]:
    langs = sorted(languages.items(), key=lambda p: (-p[1], p[0]))
    total = sum(v for _, v in langs)
    if total == 0:
        return [("None", 1)], [400], 1
    if len(langs) > 4:
        parts = langs[:4] + [("Other", sum(v for _, v in langs[4:]))]
    else:
        parts = langs
    exact = [v * 400 / total for _, v in parts]
    counts = [int(p) for p in exact]
    rem = 400 - sum(counts)
    for j in sorted(range(len(parts)), key=lambda i: counts[i] - exact[i])[:rem]:
        counts[j] += 1
    return parts, counts, total


def compute_streak(snap: dict) -> tuple[int, str]:
    if "streak" in snap and "streak_end" in snap:
        return int(snap["streak"]), snap["streak_end"]
    end = date.fromisoformat(snap["end"])
    days = snap["days"]
    anchor = end if days.get(end.isoformat(), 0) > 0 else end - timedelta(days=1)
    streak = 0
    cursor = anchor
    while days.get(cursor.isoformat(), 0) > 0:
        streak += 1
        cursor -= timedelta(days=1)
    return streak, anchor.isoformat()


def build_card(snap: dict | None = None) -> dict:
    d = snap if snap is not None else json.loads((GEN / "snapshot.json").read_text(encoding="utf-8"))
    end = date.fromisoformat(d["end"])
    cal_start = (
        date.fromisoformat(d["cal_start"])
        if "cal_start" in d
        else end - timedelta(days=(end.weekday() + 1) % 7 + 63)
    )
    cal_levels = d.get("cal_levels", d.get("levels", {}))
    stats = d["stats"]
    langs = sorted(d["languages"].items(), key=lambda p: (-p[1], p[0]))
    parts, counts, lang_total = compute_language_parts(d["languages"])
    streak, streak_end = compute_streak(d)
    active_days = int(d.get("active_days", sum(1 for v in d["days"].values() if v > 0)))

    style = """<style>
text{font-family:Consolas,'Liberation Mono',monospace;fill:#edf6ff;font-size:17px}
.muted,.tool{fill:#b6cbe4;font-size:15px}
.hot{fill:#65c4ff;font-size:17px;font-weight:bold}
.num{fill:#eff8ff;font-weight:bold;font-size:36px}
.sub{font-size:14px;fill:#9cbbda}
@media(prefers-reduced-motion:no-preference){
.on{animation:light .42s ease-out var(--at) backwards}
@keyframes light{from{opacity:0;transform:translateY(5px)}}
.tile{animation:resolve 1.6s ease-out var(--at) backwards}
@keyframes resolve{0%{opacity:0}25%{opacity:.96;fill:#387fd5}52%{opacity:.6;fill:#245697}100%{opacity:1}}
}
</style>"""

    old = (GEN / "draft.svg").read_text(encoding="utf-8")
    hero = old[old.index('<g class="on"') : old.index('<path stroke="#1d3552" d="M36 578H')]
    hero = re.sub(r'<g class="on" [^>]*>\s*</g>\s*', "", hero)
    a, b = hero.index("<g ", hero.index("KBT887")), hero.index('<text x="309" y="218"')

    def tile(m: re.Match) -> str:
        x, y = map(int, m.groups())
        delay = ((x * 37 + y * 19 + x * y) % 83) / 100
        return f'<rect class="tile" style="--at:{delay:.2f}s" x="{x}" y="{y}"'

    name = re.sub(r'<rect x="(\d+)" y="(\d+)"', tile, re.sub(r"<g [^>]+>|</g>", "", hero[a:b]))
    for x, c in [(597, "#359bff"), (661, "#238aff")]:
        name = name.replace(
            f'x="{x}" y="139" width="13" height="13" rx="2" fill="{c}"',
            f'x="{x}" y="139" width="13" height="13" rx="2" fill="#11243c"',
        )
    for x in (613, 645):
        name = name.replace(
            f'x="{x}" y="139" width="13" height="13" rx="2" fill="#11243c"',
            f'x="{x}" y="139" width="13" height="13" rx="2" fill="#238aff"',
        )
    hero = hero[:a] + name + hero[b:]
    hero = (
        hero.replace(">STACK<", ">BUILT WITH<")
        .replace(">E-commerce<", ">Kit Studio<")
        .replace(">Build a training kit<", ">Athleisure store<")
        .replace(">BUILT WITH<", ">FEATURES<")
        .replace(
            'x="44" y="346" width="12" height="12" rx="2" fill="#359bff"',
            'x="44" y="346" width="12" height="12" rx="2" stroke="#59c6ff" stroke-width="3" fill="#070e1b"',
        )
        .replace(">Offline training log<", ">Offline workout coach<")
        .replace("KBT887   /   WINDSOR, ON", "@KBT887   /   WINDSOR, ON")
    )

    out = [
        """<svg xmlns="http://www.w3.org/2000/svg" width="960" height="1380" viewBox="0 0 960 1380" role="img" aria-labelledby="title desc">
<title id="title">Kelvin Bonner | Web designer and developer at KBTech Global</title>
<desc id="desc">Pixel portrait, selected work, development stack, public GitHub activity, language use and recent contributions. A text version follows in the README.</desc>
<!-- Brand marks from Simple Icons (CC0), https://simpleicons.org/ -->""",
        style,
        """<defs><radialGradient id="halo"><stop stop-color="#103766"/><stop offset="1" stop-color="#070e1b"/></radialGradient></defs>
<rect x=".5" y=".5" width="959" height="1379" rx="6" fill="#070e1b" stroke="#1d3552"/>
<ellipse cx="142" cy="149" rx="140" ry="128" fill="url(#halo)"/>""",
        hero,
        line(578),
        heading(43, 616, "LANGUAGES & STACK"),
        "<!--icons-->",
    ]

    icons = []
    for i, (key, title, c) in enumerate(STACK):
        x = 95 + i % 8 * 110
        y = 645 + i // 8 * 85
        icons.extend([reveal(0.55 + i * 0.06), icon(key, x - 17, y, 34, c), label(x, y + 58, title, "tool", "middle"), "</g>"])

    date_span = f"JAN 1 – {end.strftime('%b')} {end.day}, {end.year}".upper()
    out.extend([line(902), heading(43, 941, "PUBLIC ACTIVITY"), label(917, 941, date_span, "muted", "end")])

    metrics = [
        ("Commits", stats["totalCommitContributions"], "M1 12h6m10 0h6 M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0"),
        (
            "Pull requests",
            stats["totalPullRequestContributions"],
            "M5 8v8 M19 16v-7q0-4-4-4h-4m3-3-3 3 3 3 M8 5a3 3 0 1 1-6 0 3 3 0 1 1 6 0 M8 19a3 3 0 1 1-6 0 3 3 0 1 1 6 0 M22 19a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
        ),
        ("Issues", stats["totalIssueContributions"], "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v2"),
        ("Repos created", stats["totalRepositoryContributions"], "M4 19V5q0-3 3-3h13v15H7a2.5 2.5 0 1 0 0 5h13v-5M8 6h5"),
    ]
    for i, (title, n, path) in enumerate(metrics):
        x = 52 + i * 224
        out.extend(
            [
                reveal(1.1 + i * 0.1),
                f'<path transform="translate({x} 971)" fill="none" stroke="#50afff" stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="{path}"/>',
                label(x + 40, 995, n, "num"),
                label(x, 1027, title, "muted"),
                "</g>",
            ]
        )
        if i:
            out.append(f'<path stroke="#1d3552" d="M{x-31} 968v61"/>')

    out.extend([line(1057), heading(43, 1097, "LANGUAGE SHARE"), heading(513, 1097, "CONTRIBUTIONS")])

    part_colors = LANG_COLORS[: len(parts)]
    cells = [c for c, n in zip(part_colors, counts) for _ in range(n)]
    for r in range(20):
        out.append(reveal(1.2 + r * 0.049))
        for j in range(20):
            out.append(box(44 + j * 10, 1126 + r * 10, 8.2, 8.2, cells[r * 20 + j], 1.2))
        out.append("</g>")
    for i, ((lang_name, value), c) in enumerate(zip(parts, part_colors)):
        y = 1151 + i * 39
        out.extend([box(262, y - 12, 12, 12, c), label(285, y, lang_name, "muted"), label(465, y, f"{value/lang_total:.1%}", "", "end")])
    out.append(label(43, 1354, "By code bytes in public, non-fork repos", "sub"))

    cal_palette = ["#152b48", "#174e97", "#167cf5", "#46b3ff", "#91ebff"]
    total_str = f"{d['total']:,}"
    sub_x = min(668, 513 + round(len(total_str) * 21.8) + 14)
    out.extend([label(513, 1157, total_str, "num"), label(sub_x, 1155, "this year, including private", "muted")])

    for j in range(10):
        out.append(reveal(1.32 + j * 0.09))
        for i in range(7):
            day = cal_start + timedelta(days=j * 7 + i)
            if day <= end:
                out.append(box(514 + j * 21, 1181 + i * 21, 17, 17, cal_palette[cal_levels[str(day)]], 3))
        out.append("</g>")

    streak_txt = f"{streak} {'day' if streak == 1 else 'days'}"
    active_txt = f"{active_days} {'day' if active_days == 1 else 'days'}"
    cal_span = f"{cal_start.strftime('%b')} {cal_start.day:02d} – {end.strftime('%b')} {end.day:02d}"
    out.extend(
        [
            label(750, 1205, streak_txt, "hot"),
            label(750, 1228, "Current streak", "muted"),
            label(750, 1277, active_txt, "hot"),
            label(750, 1300, "Active this year", "muted"),
            label(513, 1354, cal_span, "sub"),
            label(745, 1354, "Less", "sub"),
            label(917, 1354, "More", "sub", "end"),
        ]
    )
    for i, c in enumerate(cal_palette):
        out.append(box(789 + i * 16, 1343, 12, 12, c))
    out.append("</svg>")

    svg_text = github_recolor("\n".join(out)).replace("<!--icons-->", "\n".join(icons)) + "\n"
    (REPO / "kelvin.svg").write_text(svg_text, encoding="utf-8", newline="\n")
    return {
        "snapshot": d,
        "end": end,
        "cal_start": cal_start,
        "stats": stats,
        "metrics": metrics,
        "langs": langs,
        "lang_total": lang_total,
        "counts": counts,
        "streak": streak,
        "streak_end": date.fromisoformat(streak_end),
        "active_days": active_days,
    }


if __name__ == "__main__":
    ctx = build_card()
    print(ctx["counts"], ctx["streak"], ctx["cal_start"])
