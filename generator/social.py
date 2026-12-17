from build import CELL, FG, G, GEN, LINE, REPO, build_card, icon

LINKS = [
    ("linkedin", "LinkedIn", "https://www.linkedin.com/in/kelvin-bonner-595675367"),
    ("x", "@kbkbkb233", "https://x.com/kbkbkb233"),
]


def format_languages(langs: list[tuple[str, int]], total: int) -> str:
    if not langs or total <= 0:
        return "not yet measured"
    items = [f"{k} {v/total:.2%}" for k, v in langs]
    if len(items) == 1:
        return items[0]
    return f"{', '.join(items[:-1])} and {items[-1]}"


def build_all() -> dict:
    ctx = build_card()
    d = ctx["snapshot"]
    end = ctx["end"]
    stats = ctx["stats"]
    metrics = ctx["metrics"]
    streak = ctx["streak"]
    streak_end = ctx["streak_end"]
    active_days = ctx["active_days"]

    buttons = []
    for key, name, url in LINKS:
        w = 126 if key == "x" else 116
        button = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="36" viewBox="0 0 {w} 36" role="img" aria-label="{name}">
<title>{name}</title>
<!-- Simple Icons, CC0 -->
<rect x=".5" y=".5" width="{w-1}" height="35" rx="6" fill="{CELL}" stroke="{LINE}"/>
{icon(key, 10, 9, 18, G[3])}
<text x="36" y="23" fill="{FG}" font-family="Consolas, 'Liberation Mono', monospace" font-size="14">{name}</text>
</svg>
"""
        (REPO / f"{key}.svg").write_text(button, encoding="utf-8", newline="\n")
        buttons.append(f'<a href="{url}"><img src="{key}.svg" alt="{name}"></a>')

    readme = (GEN / "draft.md").read_text(encoding="utf-8")
    end_long = f"{end.strftime('%B')} {end.day}, {end.year}"
    streak_end_short = f"{streak_end.strftime('%B')} {streak_end.day}"
    streak_clause = (
        f"with a {streak}-day streak ending {streak_end_short}"
        if streak > 0
        else "with no active streak today"
    )
    active_word = "day" if active_days == 1 else "days"
    lang_summary = format_languages(ctx["langs"], ctx["lang_total"])

    details = f"""<p align="center">
  {chr(10).join('  ' + b for b in buttons).strip()}
</p>

<details>
<summary>Stack and GitHub activity in text</summary>

I use React, Next.js, Tailwind CSS and Vite for the front end, and Node.js, Express, MongoDB and PostgreSQL for the back end. I host on Vercel, take payments with Shopify and Stripe, and send email with Resend. I build offline apps with IndexedDB and Dexie, package them for iOS and Android with Capacitor and for desktop with Electron, and test with Vitest and Playwright.

From January 1 through {end_long}, GitHub counted **{d['total']:,} contributions**, including {stats['restrictedContributionsCount']:,} private contributions. My public activity included {metrics[0][1]} commits, {metrics[1][1]} pull requests, {metrics[2][1]} issues and {metrics[3][1]} new repositories. I contributed on {active_days} {active_word}, {streak_clause}.

Language share by code bytes in my public, non-fork repositories was {lang_summary}. Each square represents about 0.25% of the total.

</details>"""

    readme = readme.replace("](kelvin.svg)", "](kelvin.svg)\n\n" + details)
    readme = readme.replace(
        "## Work with me",
        """I also built [C' Lifts](https://github.com/KBT887/clifts), an offline workout coach. It needs no account, and your data stays on your device.

## Work with me""",
    )
    readme = readme.replace("2026-12-03", d["end"])
    readme = readme.replace(
        readme.splitlines()[0],
        """<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="kelvin-still.png">
  <img src="kelvin.svg" alt="Kelvin Bonner, web designer and developer at KBTech Global. Selected work, stack and GitHub activity follow in text.">
</picture>""",
    )
    (REPO / "README.md").write_text(readme, encoding="utf-8", newline="\n")
    return ctx


if __name__ == "__main__":
    ctx = build_all()
    print(f"Built kelvin.svg, linkedin.svg, x.svg, README.md for {ctx['snapshot']['end']} (total={ctx['snapshot']['total']})")
